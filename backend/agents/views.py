import uuid

from django.db import connection, transaction
from django.db.models import Q
from rest_framework.response import Response
from rest_framework.views import APIView

from agents.identity import (
    GUEST_THREADS_LIMIT,
    OAuthVerificationError,
    attach_oauth_session_cookie,
    attach_visitor_cookie,
    authenticate_and_merge_oauth,
    build_auth_me_payload,
    clear_oauth_session_cookie,
    clear_visitor_cookie,
    resolve_or_create_visitor,
    sign_oauth_session,
)
from agents.model_catalog import get_models_catalog
from agents.models import HubUser, Thread, Turn

VALID_AGENT_IDS = {choice[0] for choice in Thread.AGENT_CHOICES}


def _correlation_id_from(request) -> str:
    return request.headers.get('X-Correlation-ID') or f'cor_{uuid.uuid4().hex}'


def _serialize_turn(turn: Turn) -> dict:
    payload = {
        'id': str(turn.id),
        'role': turn.role,
        'content': turn.content,
        'created_at': turn.created_at.isoformat(),
    }
    if turn.model_profile_id:
        payload['model_id'] = turn.model_profile_id
    if turn.model_name:
        payload['model_name'] = turn.model_name
    if turn.model_tier:
        payload['model_tier'] = turn.model_tier
    if turn.latency_ms is not None:
        payload['latency_ms'] = turn.latency_ms
    if turn.artifacts:
        payload['artifacts'] = turn.artifacts
    return payload


def _serialize_thread(thread: Thread, include_turns: bool = True) -> dict:
    owner = thread.owner
    is_public = owner.owner_type == HubUser.OWNER_PUBLIC
    owner_id = owner.visitor_id if is_public and owner.visitor_id else str(owner.id)
    payload = {
        'id': str(thread.thread_id),
        'title': thread.title,
        'is_title_custom': thread.is_title_custom,
        'agent_id': thread.agent_id,
        'owner_type': owner.owner_type,
        'owner_id': owner_id,
        'is_pinned': thread.is_pinned,
        'created_at': thread.created_at.isoformat(),
        'updated_at': thread.updated_at.isoformat(),
    }
    if include_turns:
        payload['turns'] = [_serialize_turn(turn) for turn in thread.turns.all()]
    return payload


class AuthMeView(APIView):
    """Resolve or provision the active Visitor Identity and return Guest Sandbox quota."""

    authentication_classes = []
    permission_classes = []

    def get(self, request):
        correlation_id = _correlation_id_from(request)
        hub_user, signed_cookie = resolve_or_create_visitor(request)
        payload = build_auth_me_payload(hub_user)
        response = Response(payload, status=200)
        response['X-Correlation-ID'] = correlation_id
        attach_visitor_cookie(response, signed_cookie)
        return response


class ModelsCatalogView(APIView):
    """Return Cloud and Local Model Profiles with 30s-cached local runtime probing."""

    authentication_classes = []
    permission_classes = []

    def get(self, request):
        correlation_id = _correlation_id_from(request)
        refresh_param = str(request.query_params.get('refresh', '')).strip().lower()
        force_refresh = refresh_param in {'1', 'true', 'yes'}
        payload = get_models_catalog(force_refresh=force_refresh)
        response = Response(payload, status=200)
        response['X-Correlation-ID'] = correlation_id
        return response


class ModelsRefreshView(APIView):
    """Force-refresh Local Model Profiles by bypassing the 30s cache."""

    authentication_classes = []
    permission_classes = []

    def post(self, request):
        correlation_id = _correlation_id_from(request)
        payload = get_models_catalog(force_refresh=True)
        response = Response(payload, status=200)
        response['X-Correlation-ID'] = correlation_id
        return response


class AuthOAuthView(APIView):
    """Verify Supabase Google OAuth JWT, merge guest threads idempotently, and set session cookie."""

    authentication_classes = []
    permission_classes = []

    def post(self, request):
        correlation_id = _correlation_id_from(request)
        data = request.data if isinstance(request.data, dict) else {}
        token = data.get('access_token') or ''
        if not token:
            auth_header = request.headers.get('Authorization', '')
            if auth_header.startswith('Bearer '):
                token = auth_header[7:].strip()

        try:
            oauth_user, merged_count = authenticate_and_merge_oauth(request, token)
        except OAuthVerificationError as exc:
            response = Response(
                {
                    'code': 'UNAUTHENTICATED',
                    'message': str(exc),
                    'id_correlation': correlation_id,
                    'error_class': 'permanent',
                },
                status=401,
            )
            response['X-Correlation-ID'] = correlation_id
            return response

        payload = build_auth_me_payload(oauth_user)
        payload['merged_threads_count'] = merged_count
        response = Response(payload, status=200)
        response['X-Correlation-ID'] = correlation_id
        attach_oauth_session_cookie(response, sign_oauth_session(str(oauth_user.id)))
        clear_visitor_cookie(response)
        return response


class AuthLogoutView(APIView):
    """Clear the active OAuth session (and visitor cookie) and return 204."""

    authentication_classes = []
    permission_classes = []

    def post(self, request):
        correlation_id = _correlation_id_from(request)
        response = Response(status=204)
        response['X-Correlation-ID'] = correlation_id
        clear_oauth_session_cookie(response)
        clear_visitor_cookie(response)
        return response


class ThreadListCreateView(APIView):
    """List caller-scoped threads (with ?q= ILIKE search) or create a new Thread."""

    authentication_classes = []
    permission_classes = []

    def get(self, request):
        correlation_id = _correlation_id_from(request)
        hub_user, signed_cookie = resolve_or_create_visitor(request)
        queryset = Thread.objects.filter(owner=hub_user).select_related('owner').prefetch_related('turns')

        agent_id = request.query_params.get('agent_id', '').strip()
        if agent_id:
            queryset = queryset.filter(agent_id=agent_id)

        query = request.query_params.get('q', '').strip()
        if query:
            queryset = queryset.filter(
                Q(title__icontains=query) | Q(turns__content__icontains=query)
            ).distinct()

        threads = [_serialize_thread(thread) for thread in queryset.order_by('-is_pinned', '-updated_at')]
        response = Response({'threads': threads}, status=200)
        response['X-Correlation-ID'] = correlation_id
        attach_visitor_cookie(response, signed_cookie)
        return response

    def post(self, request):
        correlation_id = _correlation_id_from(request)
        hub_user, signed_cookie = resolve_or_create_visitor(request)

        if (
            hub_user.owner_type == HubUser.OWNER_PUBLIC
            and hub_user.threads.count() >= GUEST_THREADS_LIMIT
        ):
            response = Response(
                {
                    'code': 'RATE_LIMITED',
                    'message': f'Guest Sandbox is limited to {GUEST_THREADS_LIMIT} active threads. Sign in with Google to continue.',
                    'id_correlation': correlation_id,
                    'error_class': 'permanent',
                },
                status=429,
            )
            response['X-Correlation-ID'] = correlation_id
            attach_visitor_cookie(response, signed_cookie)
            return response

        data = request.data if isinstance(request.data, dict) else {}
        agent_id = data.get('agent_id', Thread.AGENT_GENERAL)
        if agent_id not in VALID_AGENT_IDS:
            response = Response(
                {
                    'code': 'INVALID_AGENT_ID',
                    'message': f'Unsupported agent_id: {agent_id}',
                    'id_correlation': correlation_id,
                    'error_class': 'permanent',
                },
                status=400,
            )
            response['X-Correlation-ID'] = correlation_id
            attach_visitor_cookie(response, signed_cookie)
            return response

        raw_title = data.get('title')
        title = str(raw_title).strip() if raw_title is not None and str(raw_title).strip() else 'New chat'
        is_title_custom = bool(raw_title is not None and str(raw_title).strip() and title != 'New chat')

        thread = Thread.objects.create(
            owner=hub_user,
            agent_id=agent_id,
            title=title[:255],
            is_title_custom=is_title_custom,
        )
        response = Response(_serialize_thread(thread), status=201)
        response['X-Correlation-ID'] = correlation_id
        attach_visitor_cookie(response, signed_cookie)
        return response


LANGGRAPH_CHECKPOINT_TABLES = ('checkpoints', 'checkpoint_blobs', 'checkpoint_writes')


class ThreadDetailView(APIView):
    """Retrieve, update (pin/rename), or transactionally delete a Thread and its checkpoints."""

    authentication_classes = []
    permission_classes = []

    def _get_owned_thread(self, hub_user: HubUser, thread_id):
        return (
            Thread.objects.filter(thread_id=thread_id, owner=hub_user)
            .select_related('owner')
            .prefetch_related('turns')
            .first()
        )

    def get(self, request, thread_id):
        correlation_id = _correlation_id_from(request)
        hub_user, signed_cookie = resolve_or_create_visitor(request)
        thread = self._get_owned_thread(hub_user, thread_id)
        if thread is None:
            response = Response(
                {
                    'code': 'THREAD_NOT_FOUND',
                    'message': 'Thread not found.',
                    'id_correlation': correlation_id,
                    'error_class': 'permanent',
                },
                status=404,
            )
            response['X-Correlation-ID'] = correlation_id
            attach_visitor_cookie(response, signed_cookie)
            return response

        response = Response(_serialize_thread(thread), status=200)
        response['X-Correlation-ID'] = correlation_id
        attach_visitor_cookie(response, signed_cookie)
        return response

    def patch(self, request, thread_id):
        correlation_id = _correlation_id_from(request)
        hub_user, signed_cookie = resolve_or_create_visitor(request)
        thread = self._get_owned_thread(hub_user, thread_id)
        if thread is None:
            response = Response(
                {
                    'code': 'THREAD_NOT_FOUND',
                    'message': 'Thread not found.',
                    'id_correlation': correlation_id,
                    'error_class': 'permanent',
                },
                status=404,
            )
            response['X-Correlation-ID'] = correlation_id
            attach_visitor_cookie(response, signed_cookie)
            return response

        data = request.data if isinstance(request.data, dict) else {}
        if 'agent_id' in data and data['agent_id'] != thread.agent_id:
            response = Response(
                {
                    'code': 'IMMUTABLE_AGENT_BINDING',
                    'message': 'A Thread cannot change its Specialized Agent after creation.',
                    'id_correlation': correlation_id,
                    'error_class': 'permanent',
                },
                status=400,
            )
            response['X-Correlation-ID'] = correlation_id
            attach_visitor_cookie(response, signed_cookie)
            return response

        update_fields = ['updated_at']
        if 'title' in data:
            new_title = str(data['title']).strip()
            if not new_title:
                response = Response(
                    {
                        'code': 'INVALID_TITLE',
                        'message': 'Thread title cannot be empty.',
                        'id_correlation': correlation_id,
                        'error_class': 'permanent',
                    },
                    status=400,
                )
                response['X-Correlation-ID'] = correlation_id
                attach_visitor_cookie(response, signed_cookie)
                return response
            thread.title = new_title[:255]
            thread.is_title_custom = True
            update_fields.extend(['title', 'is_title_custom'])

        if 'is_pinned' in data:
            thread.is_pinned = bool(data['is_pinned'])
            update_fields.append('is_pinned')

        thread.save(update_fields=update_fields)
        response = Response(_serialize_thread(thread), status=200)
        response['X-Correlation-ID'] = correlation_id
        attach_visitor_cookie(response, signed_cookie)
        return response

    def delete(self, request, thread_id):
        correlation_id = _correlation_id_from(request)
        hub_user, signed_cookie = resolve_or_create_visitor(request)
        thread = self._get_owned_thread(hub_user, thread_id)
        if thread is None:
            response = Response(
                {
                    'code': 'THREAD_NOT_FOUND',
                    'message': 'Thread not found.',
                    'id_correlation': correlation_id,
                    'error_class': 'permanent',
                },
                status=404,
            )
            response['X-Correlation-ID'] = correlation_id
            attach_visitor_cookie(response, signed_cookie)
            return response

        tid = str(thread.thread_id)
        with transaction.atomic():
            thread.delete()
            with connection.cursor() as cursor:
                for table in LANGGRAPH_CHECKPOINT_TABLES:
                    cursor.execute('SELECT to_regclass(%s)', [table])
                    if cursor.fetchone()[0] is not None:
                        cursor.execute(f'DELETE FROM {table} WHERE thread_id = %s', [tid])

        response = Response(status=204)
        response['X-Correlation-ID'] = correlation_id
        attach_visitor_cookie(response, signed_cookie)
        return response
