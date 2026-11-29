import json
import time
import uuid

from django.db import connection, transaction
from django.db.models import F, Q
from django.http import StreamingHttpResponse
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from agents import multimodal

from agents.identity import (
    GUEST_THREADS_LIMIT,
    GUEST_TURNS_LIMIT,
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
from agents.llm_factory import (
    find_suggested_fallback,
    get_agent_requirements,
    refine_thread_title,
    stream_chat_completion,
)
from agents.model_catalog import get_models_catalog
from agents.models import HubUser, RagDocument, Thread, Turn, WorkspaceSheet

_DEFAULT_SANDBOX_SHEET_ROWS = [
    {
        'id': 1,
        'service': 'Gemini 2.5 Flash',
        'category': 'Cloud LLM',
        'monthly': '$12',
        'status': 'Active',
    },
    {
        'id': 2,
        'service': 'Ollama Local (qwen2.5)',
        'category': 'Local LLM',
        'monthly': '$0',
        'status': 'Active',
    },
    {
        'id': 3,
        'service': 'Pinecone Vector Index',
        'category': 'RAG Store',
        'monthly': '$19',
        'status': 'Review',
    },
]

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


def _error_response(
    *,
    code: str,
    message: str,
    status: int,
    correlation_id: str,
    signed_cookie: str | None,
    error_class: str = 'permanent',
    suggested_fallback_model_id: str | None = None,
) -> Response:
    payload: dict = {
        'code': code,
        'message': message,
        'id_correlation': correlation_id,
        'error_class': error_class,
    }
    if suggested_fallback_model_id:
        payload['suggested_fallback_model_id'] = suggested_fallback_model_id
    response = Response(payload, status=status)
    response['X-Correlation-ID'] = correlation_id
    attach_visitor_cookie(response, signed_cookie)
    return response


def _sse_frame(event_payload: dict) -> str:
    return f'data: {json.dumps(event_payload)}\n\n'


class ChatView(APIView):
    """Synchronous pre-flight validation + ASGI SSE streaming chat endpoint."""

    authentication_classes = []
    permission_classes = []

    def post(self, request):
        correlation_id = _correlation_id_from(request)
        hub_user, signed_cookie = resolve_or_create_visitor(request)
        data = request.data if isinstance(request.data, dict) else {}

        message = str(data.get('message', '')).strip()
        if not message:
            return _error_response(
                code='INVALID_MESSAGE',
                message='Message cannot be empty.',
                status=400,
                correlation_id=correlation_id,
                signed_cookie=signed_cookie,
            )

        agent_id = data.get('agent_id', Thread.AGENT_GENERAL)
        if agent_id not in VALID_AGENT_IDS:
            return _error_response(
                code='INVALID_AGENT_ID',
                message=f'Unsupported agent_id: {agent_id}',
                status=400,
                correlation_id=correlation_id,
                signed_cookie=signed_cookie,
            )

        thread_id = data.get('thread_id')
        thread: Thread | None = None
        if thread_id:
            thread = Thread.objects.filter(thread_id=thread_id, owner=hub_user).first()
            if thread is None:
                return _error_response(
                    code='THREAD_NOT_FOUND',
                    message='Thread not found.',
                    status=404,
                    correlation_id=correlation_id,
                    signed_cookie=signed_cookie,
                )
            if thread.agent_id != agent_id:
                return _error_response(
                    code='IMMUTABLE_AGENT_BINDING',
                    message='A Thread cannot change its Specialized Agent after creation.',
                    status=400,
                    correlation_id=correlation_id,
                    signed_cookie=signed_cookie,
                )

        # Guest Sandbox limits
        if hub_user.owner_type == HubUser.OWNER_PUBLIC:
            if hub_user.turns_used_24h >= GUEST_TURNS_LIMIT:
                return _error_response(
                    code='RATE_LIMITED',
                    message=f'Guest Sandbox is limited to {GUEST_TURNS_LIMIT} turns per 24 hours. Sign in with Google to continue.',
                    status=429,
                    correlation_id=correlation_id,
                    signed_cookie=signed_cookie,
                    error_class='transient',
                )
            if thread is None and hub_user.threads.count() >= GUEST_THREADS_LIMIT:
                return _error_response(
                    code='RATE_LIMITED',
                    message=f'Guest Sandbox is limited to {GUEST_THREADS_LIMIT} active threads. Sign in with Google to continue.',
                    status=429,
                    correlation_id=correlation_id,
                    signed_cookie=signed_cookie,
                    error_class='transient',
                )

        raw_attachment_ids = data.get('attachment_ids')
        attachment_ids = (
            [str(item).strip() for item in raw_attachment_ids if str(item).strip()]
            if isinstance(raw_attachment_ids, list)
            else []
        )

        # Model & capability pre-flight
        model_id = str(data.get('model_id') or data.get('model_profile_id') or '').strip()
        catalog = get_models_catalog()
        cloud_map = {m['id']: m for m in catalog['cloud']}
        local_map = {m['id']: m for m in catalog['local']}
        local_status = catalog['local_runtime']['status']

        reqs = get_agent_requirements(agent_id)
        requires_tools = reqs['tools']
        requires_vision = reqs['vision']
        suggested_fallback = find_suggested_fallback(
            catalog,
            requires_tools=requires_tools,
            requires_vision=requires_vision,
        )

        model_profile = cloud_map.get(model_id) or local_map.get(model_id)

        if model_profile is None:
            is_local_hint = model_id.startswith('ollama/') or model_id in local_map or local_status == 'offline'
            if model_id.startswith('ollama/') or (is_local_hint and model_id not in cloud_map and local_status == 'offline'):
                return _error_response(
                    code='LOCAL_RUNTIME_OFFLINE',
                    message='Local LLM runtime is offline. Start Ollama/LM Studio/vLLM or switch to a Cloud model.',
                    status=503,
                    correlation_id=correlation_id,
                    signed_cookie=signed_cookie,
                    error_class='transient',
                    suggested_fallback_model_id=suggested_fallback,
                )
            return _error_response(
                code='UNKNOWN_MODEL',
                message=f'Unknown model_id: {model_id}',
                status=400,
                correlation_id=correlation_id,
                signed_cookie=signed_cookie,
                suggested_fallback_model_id=suggested_fallback,
            )

        if model_profile.get('tier') == 'local' and local_status == 'offline':
            return _error_response(
                code='LOCAL_RUNTIME_OFFLINE',
                message='Local LLM runtime is offline. Switch to a Cloud model to continue.',
                status=503,
                correlation_id=correlation_id,
                signed_cookie=signed_cookie,
                error_class='transient',
                suggested_fallback_model_id=suggested_fallback,
            )

        if not model_profile.get('available', False):
            return _error_response(
                code='MODEL_UNAVAILABLE',
                message=f"Model '{model_profile['name']}' is not configured on the server.",
                status=400,
                correlation_id=correlation_id,
                signed_cookie=signed_cookie,
                suggested_fallback_model_id=suggested_fallback,
            )

        caps = model_profile.get('capabilities', {})
        missing_caps = []
        if requires_tools and not caps.get('tools', False):
            missing_caps.append('tools')
        if requires_vision and not caps.get('vision', False):
            missing_caps.append('vision')

        if missing_caps:
            return _error_response(
                code='CAPABILITY_MISMATCH',
                message=(
                    f"Model '{model_profile['name']}' lacks required capability "
                    f"({', '.join(missing_caps)}) for the {agent_id} agent."
                ),
                status=400,
                correlation_id=correlation_id,
                signed_cookie=signed_cookie,
                suggested_fallback_model_id=suggested_fallback,
            )

        toggles = data.get('toggles') if isinstance(data.get('toggles'), dict) else {}
        location = data.get('location') if isinstance(data.get('location'), dict) else None
        attachment_ids = (
            [str(item) for item in data['attachment_ids']]
            if isinstance(data.get('attachment_ids'), list)
            else None
        )

        # Persist thread & user turn before streaming
        if thread is None:
            thread = Thread.objects.create(
                owner=hub_user,
                agent_id=agent_id,
                title=message[:48] or 'New chat',
                is_title_custom=False,
                last_model_profile_id=model_id,
            )
            is_turn_one = True
        else:
            is_turn_one = thread.turns.count() == 0
            if is_turn_one and not thread.is_title_custom:
                thread.title = message[:48] or 'New chat'
            thread.last_model_profile_id = model_id
            thread.save(update_fields=['title', 'last_model_profile_id', 'updated_at'])

        history = [
            {'role': t.role, 'content': t.content}
            for t in thread.turns.order_by('created_at')
        ]

        Turn.objects.create(
            thread=thread,
            role=Turn.ROLE_USER,
            content=message,
            toggles=toggles,
        )

        if hub_user.owner_type == HubUser.OWNER_PUBLIC:
            HubUser.objects.filter(pk=hub_user.pk).update(
                turns_used_24h=F('turns_used_24h') + 1,
            )

        assistant_turn_id = uuid.uuid4()

        def event_stream():
            start_ts = time.monotonic()
            yield _sse_frame(
                {
                    'type': 'turn.started',
                    'thread_id': str(thread.thread_id),
                    'turn_id': str(assistant_turn_id),
                    'id_correlation': correlation_id,
                }
            )

            chunks: list[str] = []
            artifacts: list[dict] = []

            try:
                for event in stream_chat_completion(
                    model_profile=model_profile,
                    agent_id=agent_id,
                    message=message,
                    history=history,
                    toggles=toggles,
                    location=location,
                    attachment_ids=attachment_ids,
                ):
                    event_type = event.get('type')
                    if event_type == 'token.delta':
                        delta = str(event.get('delta', ''))
                        if delta:
                            chunks.append(delta)
                            yield _sse_frame({'type': 'token.delta', 'delta': delta})
                    elif event_type == 'artifact.ready':
                        artifact = event.get('artifact')
                        if isinstance(artifact, dict):
                            artifacts.append(artifact)
                            yield _sse_frame({'type': 'artifact.ready', 'artifact': artifact})
            except Exception as exc:
                yield _sse_frame(
                    {
                        'type': 'turn.failed',
                        'code': 'STREAM_EXECUTION_FAILED',
                        'message': str(exc) or 'LLM execution failed mid-stream.',
                        'error_class': 'transient',
                        'suggested_fallback_model_id': suggested_fallback,
                    }
                )
                yield 'data: [DONE]\n\n'
                return

            latency_ms = max(1, int((time.monotonic() - start_ts) * 1000))
            full_content = ''.join(chunks)

            assistant_turn = Turn.objects.create(
                id=assistant_turn_id,
                thread=thread,
                role=Turn.ROLE_ASSISTANT,
                content=full_content,
                model_profile_id=model_profile['id'],
                model_name=model_profile['name'],
                model_tier=model_profile['tier'],
                latency_ms=latency_ms,
                toggles=toggles,
                artifacts=artifacts,
            )

            refined_title: str | None = None
            if is_turn_one and not thread.is_title_custom:
                refined_title = refine_thread_title(message, full_content)
                thread.title = refined_title
                thread.save(update_fields=['title', 'updated_at'])
            else:
                thread.save(update_fields=['updated_at'])

            completed_event: dict = {
                'type': 'turn.completed',
                'thread_id': str(thread.thread_id),
                'turn': _serialize_turn(assistant_turn),
            }
            if refined_title:
                completed_event['refined_title'] = refined_title

            yield _sse_frame(completed_event)
            yield 'data: [DONE]\n\n'

        response = StreamingHttpResponse(event_stream(), content_type='text/event-stream')
        response['Cache-Control'] = 'no-cache'
        response['X-Accel-Buffering'] = 'no'
        response['X-Correlation-ID'] = correlation_id
        attach_visitor_cookie(response, signed_cookie)
        return response


_ALLOWED_IMAGE_MIME_TYPES = {'image/jpeg', 'image/png', 'image/webp', 'image/gif'}
_MAX_IMAGE_UPLOAD_BYTES = 10 * 1024 * 1024


class UploadView(APIView):
    """Handle multipart image uploads for Food Vision (04) and attachments."""

    parser_classes = [MultiPartParser]

    def post(self, request):
        correlation_id = _correlation_id_from(request)
        _, signed_cookie = resolve_or_create_visitor(request)

        uploaded = request.FILES.get('file')
        if uploaded is None:
            return _error_response(
                code='INVALID_UPLOAD',
                message="Multipart field 'file' is required.",
                status=400,
                correlation_id=correlation_id,
                signed_cookie=signed_cookie,
            )

        mime_type = (uploaded.content_type or '').split(';')[0].strip().lower()
        if mime_type not in _ALLOWED_IMAGE_MIME_TYPES:
            return _error_response(
                code='INVALID_UPLOAD',
                message='Only JPEG, PNG, WebP, or GIF image uploads are supported.',
                status=400,
                correlation_id=correlation_id,
                signed_cookie=signed_cookie,
            )

        raw_bytes = uploaded.read()
        if not raw_bytes or len(raw_bytes) > _MAX_IMAGE_UPLOAD_BYTES:
            return _error_response(
                code='INVALID_UPLOAD',
                message='Uploaded image must be non-empty and under 10 MB.',
                status=400,
                correlation_id=correlation_id,
                signed_cookie=signed_cookie,
            )

        dto = multimodal.store_uploaded_image(
            filename=uploaded.name or 'upload.png',
            mime_type=mime_type,
            raw_bytes=raw_bytes,
        )
        response = Response(dto, status=201)
        response['X-Correlation-ID'] = correlation_id
        attach_visitor_cookie(response, signed_cookie)
        return response


_MAX_AUDIO_UPLOAD_BYTES = 25 * 1024 * 1024


class VoiceTranscribeView(APIView):
    """Transcribe browser-captured audio via Groq/OpenAI Whisper (Agent 06)."""

    parser_classes = [MultiPartParser]

    def post(self, request):
        correlation_id = _correlation_id_from(request)
        _, signed_cookie = resolve_or_create_visitor(request)

        audio_file = request.FILES.get('audio')
        if audio_file is None:
            return _error_response(
                code='INVALID_AUDIO',
                message="Multipart field 'audio' is required.",
                status=400,
                correlation_id=correlation_id,
                signed_cookie=signed_cookie,
            )

        raw_bytes = audio_file.read()
        if not raw_bytes or len(raw_bytes) > _MAX_AUDIO_UPLOAD_BYTES:
            return _error_response(
                code='INVALID_AUDIO',
                message='Audio recording must be non-empty and under 25 MB.',
                status=400,
                correlation_id=correlation_id,
                signed_cookie=signed_cookie,
            )

        mime_type = (audio_file.content_type or 'audio/webm').split(';')[0].strip().lower()
        try:
            result = multimodal.transcribe_audio(
                audio_bytes=raw_bytes,
                filename=audio_file.name or 'voice-input.webm',
                mime_type=mime_type,
            )
        except multimodal.SttUnavailableError as exc:
            return _error_response(
                code='STT_UNAVAILABLE',
                message=str(exc),
                status=503,
                correlation_id=correlation_id,
                signed_cookie=signed_cookie,
                error_class='degraded',
            )
        except Exception as exc:
            return _error_response(
                code='STT_PROVIDER_ERROR',
                message=str(exc) or 'Speech-to-text transcription failed.',
                status=502,
                correlation_id=correlation_id,
                signed_cookie=signed_cookie,
                error_class='transient',
            )

        response = Response(result, status=200)
        response['X-Correlation-ID'] = correlation_id
        attach_visitor_cookie(response, signed_cookie)
        return response


def _sanitize_sheet_rows(raw_rows: object) -> list[dict] | None:
    if not isinstance(raw_rows, list):
        return None
    cleaned: list[dict] = []
    for idx, item in enumerate(raw_rows, start=1):
        if not isinstance(item, dict):
            return None
        row_id = item.get('id', idx)
        if not isinstance(row_id, int):
            row_id = idx
        status = item.get('status', 'Active')
        if status not in ('Active', 'Review'):
            status = 'Active'
        cleaned.append(
            {
                'id': row_id,
                'service': str(item.get('service', '')).strip(),
                'category': str(item.get('category', 'General')).strip() or 'General',
                'monthly': str(item.get('monthly', '$0')).strip() or '$0',
                'status': status,
            }
        )
    return cleaned


class SheetsWorkspaceView(APIView):
    """Read or update per-user editable Sheet rows (OAuth Drive or Demo Sandbox)."""

    authentication_classes = []
    permission_classes = []

    def _serialize(self, sheet: WorkspaceSheet, hub_user: HubUser) -> dict:
        mode = 'oauth' if hub_user.owner_type == HubUser.OWNER_OAUTH else 'sandbox'
        return {
            'sheet_name': sheet.sheet_name,
            'mode': mode,
            'rows': sheet.rows,
            'updated_at': sheet.updated_at.isoformat(),
        }

    def get(self, request):
        correlation_id = _correlation_id_from(request)
        hub_user, signed_cookie = resolve_or_create_visitor(request)
        sheet, created = WorkspaceSheet.objects.get_or_create(
            owner=hub_user,
            defaults={
                'sheet_name': 'Q4_AI_Hub_Tracker',
                'rows': list(_DEFAULT_SANDBOX_SHEET_ROWS),
            },
        )
        if not created and not sheet.rows:
            sheet.rows = list(_DEFAULT_SANDBOX_SHEET_ROWS)
            sheet.save(update_fields=['rows', 'updated_at'])

        response = Response(self._serialize(sheet, hub_user), status=200)
        response['X-Correlation-ID'] = correlation_id
        attach_visitor_cookie(response, signed_cookie)
        return response

    def put(self, request):
        correlation_id = _correlation_id_from(request)
        hub_user, signed_cookie = resolve_or_create_visitor(request)
        data = request.data if isinstance(request.data, dict) else {}
        cleaned_rows = _sanitize_sheet_rows(data.get('rows'))
        if cleaned_rows is None:
            return Response(
                {
                    'code': 'INVALID_SHEET_ROWS',
                    'message': 'rows must be a list of sheet row objects.',
                    'id_correlation': correlation_id,
                    'error_class': 'permanent',
                },
                status=400,
                headers={'X-Correlation-ID': correlation_id},
            )

        sheet_name = str(data.get('sheet_name') or 'Q4_AI_Hub_Tracker').strip()[:150] or 'Q4_AI_Hub_Tracker'
        sheet, _ = WorkspaceSheet.objects.update_or_create(
            owner=hub_user,
            defaults={
                'sheet_name': sheet_name,
                'rows': cleaned_rows,
            },
        )
        response = Response(self._serialize(sheet, hub_user), status=200)
        response['X-Correlation-ID'] = correlation_id
        attach_visitor_cookie(response, signed_cookie)
        return response


def _format_file_size(num_bytes: int) -> str:
    if num_bytes >= 1024 * 1024:
        return f'{num_bytes / (1024 * 1024):.1f} MB'
    return f'{max(1, round(num_bytes / 1024))} KB'


def _extract_pdf_stats(uploaded_file) -> tuple[int, int]:
    """Return (pages, chunks) for an uploaded PDF using pypdf if available, else byte-size estimate."""
    raw_bytes = uploaded_file.read()
    uploaded_file.seek(0)
    try:
        import io
        from pypdf import PdfReader

        reader = PdfReader(io.BytesIO(raw_bytes))
        pages = max(1, len(reader.pages))
        text_len = sum(len(page.extract_text() or '') for page in reader.pages)
        chunks = max(1, (text_len + 799) // 800) if text_len > 0 else pages
        return pages, chunks
    except Exception:
        estimated_pages = max(1, raw_bytes.count(b'/Type /Page'))
        estimated_chunks = max(estimated_pages, (len(raw_bytes) + 1999) // 2000)
        return estimated_pages, estimated_chunks


class RagUploadView(APIView):
    """Upload and index a PDF document for Agent 07 RAG grounding."""

    authentication_classes = []
    permission_classes = []
    parser_classes = [MultiPartParser, FormParser]

    def post(self, request):
        correlation_id = _correlation_id_from(request)
        hub_user, signed_cookie = resolve_or_create_visitor(request)
        uploaded_file = request.FILES.get('file')
        if uploaded_file is None:
            return Response(
                {
                    'code': 'MISSING_FILE',
                    'message': 'A PDF file is required in form field "file".',
                    'id_correlation': correlation_id,
                    'error_class': 'permanent',
                },
                status=400,
                headers={'X-Correlation-ID': correlation_id},
            )

        filename = str(getattr(uploaded_file, 'name', '') or 'document.pdf')
        content_type = str(getattr(uploaded_file, 'content_type', '') or '')
        if not (filename.lower().endswith('.pdf') or content_type == 'application/pdf'):
            return Response(
                {
                    'code': 'UNSUPPORTED_FILE_TYPE',
                    'message': 'Only PDF files are supported for RAG indexing.',
                    'id_correlation': correlation_id,
                    'error_class': 'permanent',
                },
                status=400,
                headers={'X-Correlation-ID': correlation_id},
            )

        pages, chunks = _extract_pdf_stats(uploaded_file)
        size_label = _format_file_size(int(getattr(uploaded_file, 'size', 0) or 0))
        vector_store = str(request.data.get('vector_store') or 'pinecone').strip() or 'pinecone'

        doc = RagDocument.objects.create(
            owner=hub_user,
            name=filename[:255],
            pages=pages,
            chunks=chunks,
            size=size_label,
            status=RagDocument.STATUS_READY,
            vector_store=vector_store[:32],
        )

        response = Response(
            {
                'id': str(doc.id),
                'name': doc.name,
                'pages': doc.pages,
                'chunks': doc.chunks,
                'size': doc.size,
                'status': doc.status,
            },
            status=201,
        )
        response['X-Correlation-ID'] = correlation_id
        attach_visitor_cookie(response, signed_cookie)
        return response
