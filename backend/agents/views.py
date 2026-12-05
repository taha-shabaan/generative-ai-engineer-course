import json
import os
import time
import uuid

from django.conf import settings
from django.db import connection, transaction
from django.db.models import Q
from django.http import StreamingHttpResponse
import redis
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from agents import multimodal
from agents import storage as media_storage
from agents.budget import (
    BudgetExceededError,
    build_budget_snapshot,
    check_and_reserve_budget,
    find_ollama_fallback,
    settle_budget_spend,
)
from agents.models import Attachment, HubUser, RagDocument, Run, Thread, Turn, WorkspaceSheet, purge_langgraph_checkpoints
from agents.observability import sanitize_payload

from agents.identity import (
    GuestQuotaExceededError,
    OAuthVerificationError,
    assert_can_create_thread,
    attach_oauth_session_cookie,
    attach_visitor_cookie,
    authenticate_and_merge_oauth,
    build_auth_me_payload,
    clear_oauth_session_cookie,
    clear_visitor_cookie,
    resolve_or_create_visitor,
    sign_oauth_session,
)
from agents.llm_factory import stream_chat_completion
from agents.model_catalog import get_models_catalog
from agents.turn_runner import TurnRunner, TurnValidationError
from agents.tasks import process_rag_document_task, send_bulk_email_report_task
from agents.vector_store import extract_document_chunks, get_vector_store
from agents.workspace_oauth import (
    WorkspaceOAuthError,
    build_workspace_connect_url,
    exchange_workspace_code,
    get_workspace_status,
    resolve_workspace_access_token,
    revoke_workspace_tokens,
)
from ai_engine.workspace import (
    append_google_sheet_row,
    default_workspace_http_request as workspace_http_request,
    read_google_sheet,
    write_google_sheet_rows,
)
from agents.models import (
    HubUser,
    Thread,
    Turn,
    WorkspaceSheet,
    purge_langgraph_checkpoints,
)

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


def _json_response(
    payload: dict | None = None,
    *,
    status: int = 200,
    correlation_id: str,
    signed_cookie: str | None = None,
) -> Response:
    response = Response(payload, status=status) if payload is not None else Response(status=status)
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
    extra: dict | None = None,
) -> Response:
    payload: dict = {
        'code': code,
        'message': message,
        'id_correlation': correlation_id,
        'error_class': error_class,
    }
    if suggested_fallback_model_id:
        payload['suggested_fallback_model_id'] = suggested_fallback_model_id
    if extra:
        payload.update(extra)
    return _json_response(
        payload,
        status=status,
        correlation_id=correlation_id,
        signed_cookie=signed_cookie,
    )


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
        payload['artifacts'] = [
            multimodal.hydrate_artifact_media(item) if isinstance(item, dict) else item
            for item in turn.artifacts
        ]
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


class WorkspaceOAuthStatusView(APIView):
    """Return Google Workspace OAuth connection status (or Guest Sandbox fallback state)."""

    authentication_classes = []
    permission_classes = []

    def get(self, request):
        correlation_id = _correlation_id_from(request)
        hub_user, signed_cookie = resolve_or_create_visitor(request)
        return _json_response(
            get_workspace_status(hub_user),
            status=200,
            correlation_id=correlation_id,
            signed_cookie=signed_cookie,
        )


class WorkspaceOAuthConnectView(APIView):
    """Initiate Google Workspace OAuth linking for a signed-in Google user."""

    authentication_classes = []
    permission_classes = []

    def post(self, request):
        correlation_id = _correlation_id_from(request)
        hub_user, signed_cookie = resolve_or_create_visitor(request)
        if hub_user.owner_type != HubUser.OWNER_OAUTH:
            return _error_response(
                code='UNAUTHENTICATED',
                message='Sign in with Google before connecting Google Workspace.',
                status=401,
                correlation_id=correlation_id,
                signed_cookie=signed_cookie,
            )

        data = request.data if isinstance(request.data, dict) else {}
        redirect_uri = str(data.get('redirect_uri') or '').strip() or None
        try:
            payload = build_workspace_connect_url(hub_user, redirect_uri=redirect_uri)
        except WorkspaceOAuthError as exc:
            return _error_response(
                code='WORKSPACE_OAUTH_CONFIG_ERROR',
                message=str(exc),
                status=400,
                correlation_id=correlation_id,
                signed_cookie=signed_cookie,
            )
        return _json_response(payload, status=200, correlation_id=correlation_id)


class WorkspaceOAuthCallbackView(APIView):
    """Complete Google Workspace OAuth linking by exchanging code and storing encrypted tokens."""

    authentication_classes = []
    permission_classes = []

    def post(self, request):
        correlation_id = _correlation_id_from(request)
        hub_user, signed_cookie = resolve_or_create_visitor(request)
        if hub_user.owner_type != HubUser.OWNER_OAUTH:
            return _error_response(
                code='UNAUTHENTICATED',
                message='Sign in with Google before connecting Google Workspace.',
                status=401,
                correlation_id=correlation_id,
                signed_cookie=signed_cookie,
            )

        data = request.data if isinstance(request.data, dict) else {}
        code = str(data.get('code') or '')
        state = str(data.get('state') or '')
        redirect_uri = str(data.get('redirect_uri') or '').strip() or None
        try:
            exchange_workspace_code(
                hub_user,
                code=code,
                state=state,
                redirect_uri=redirect_uri,
            )
        except WorkspaceOAuthError as exc:
            return _error_response(
                code='WORKSPACE_OAUTH_ERROR',
                message=str(exc),
                status=400,
                correlation_id=correlation_id,
                signed_cookie=signed_cookie,
            )

        return _json_response(
            get_workspace_status(hub_user),
            status=200,
            correlation_id=correlation_id,
        )


class WorkspaceOAuthDisconnectView(APIView):
    """Revoke and delete stored Google Workspace OAuth credentials for the signed-in user."""

    authentication_classes = []
    permission_classes = []

    def post(self, request):
        correlation_id = _correlation_id_from(request)
        hub_user, signed_cookie = resolve_or_create_visitor(request)
        if hub_user.owner_type != HubUser.OWNER_OAUTH:
            return _error_response(
                code='UNAUTHENTICATED',
                message='Sign in with Google before disconnecting Google Workspace.',
                status=401,
                correlation_id=correlation_id,
                signed_cookie=signed_cookie,
            )

        revoke_workspace_tokens(hub_user)
        return _json_response(
            get_workspace_status(hub_user),
            status=200,
            correlation_id=correlation_id,
        )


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
        return _json_response(
            {'threads': threads},
            status=200,
            correlation_id=correlation_id,
            signed_cookie=signed_cookie,
        )

    def post(self, request):
        correlation_id = _correlation_id_from(request)
        hub_user, signed_cookie = resolve_or_create_visitor(request)

        try:
            assert_can_create_thread(hub_user)
        except GuestQuotaExceededError as exc:
            return _error_response(
                code='RATE_LIMITED',
                message=str(exc),
                status=429,
                correlation_id=correlation_id,
                signed_cookie=signed_cookie,
            )

        data = request.data if isinstance(request.data, dict) else {}
        agent_id = data.get('agent_id', Thread.AGENT_GENERAL)
        if agent_id not in VALID_AGENT_IDS:
            return _error_response(
                code='INVALID_AGENT_ID',
                message=f'Unsupported agent_id: {agent_id}',
                status=400,
                correlation_id=correlation_id,
                signed_cookie=signed_cookie,
            )

        raw_title = data.get('title')
        title = str(raw_title).strip() if raw_title is not None and str(raw_title).strip() else 'New chat'
        is_title_custom = bool(raw_title is not None and str(raw_title).strip() and title != 'New chat')

        thread = Thread.objects.create(
            owner=hub_user,
            agent_id=agent_id,
            title=title[:255],
            is_title_custom=is_title_custom,
        )
        return _json_response(
            _serialize_thread(thread),
            status=201,
            correlation_id=correlation_id,
            signed_cookie=signed_cookie,
        )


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
            return _error_response(
                code='THREAD_NOT_FOUND',
                message='Thread not found.',
                status=404,
                correlation_id=correlation_id,
                signed_cookie=signed_cookie,
            )

        return _json_response(
            _serialize_thread(thread),
            status=200,
            correlation_id=correlation_id,
            signed_cookie=signed_cookie,
        )

    def patch(self, request, thread_id):
        correlation_id = _correlation_id_from(request)
        hub_user, signed_cookie = resolve_or_create_visitor(request)
        thread = self._get_owned_thread(hub_user, thread_id)
        if thread is None:
            return _error_response(
                code='THREAD_NOT_FOUND',
                message='Thread not found.',
                status=404,
                correlation_id=correlation_id,
                signed_cookie=signed_cookie,
            )

        data = request.data if isinstance(request.data, dict) else {}
        if 'agent_id' in data and data['agent_id'] != thread.agent_id:
            return _error_response(
                code='IMMUTABLE_AGENT_BINDING',
                message='A Thread cannot change its Specialized Agent after creation.',
                status=400,
                correlation_id=correlation_id,
                signed_cookie=signed_cookie,
            )

        update_fields = ['updated_at']
        if 'title' in data:
            new_title = str(data['title']).strip()
            if not new_title:
                return _error_response(
                    code='INVALID_TITLE',
                    message='Thread title cannot be empty.',
                    status=400,
                    correlation_id=correlation_id,
                    signed_cookie=signed_cookie,
                )
            thread.title = new_title[:255]
            thread.is_title_custom = True
            update_fields.extend(['title', 'is_title_custom'])

        if 'is_pinned' in data:
            thread.is_pinned = bool(data['is_pinned'])
            update_fields.append('is_pinned')

        thread.save(update_fields=update_fields)
        return _json_response(
            _serialize_thread(thread),
            status=200,
            correlation_id=correlation_id,
            signed_cookie=signed_cookie,
        )

    def delete(self, request, thread_id):
        correlation_id = _correlation_id_from(request)
        hub_user, signed_cookie = resolve_or_create_visitor(request)
        thread = self._get_owned_thread(hub_user, thread_id)
        if thread is None:
            return _error_response(
                code='THREAD_NOT_FOUND',
                message='Thread not found.',
                status=404,
                correlation_id=correlation_id,
                signed_cookie=signed_cookie,
            )

        tid = str(thread.thread_id)
        s3_targets: list[str] = []
        for att in Attachment.objects.filter(thread=thread):
            if att.s3_uri or att.s3_key:
                s3_targets.append(att.s3_uri or att.s3_key)
        for doc in RagDocument.objects.filter(thread=thread):
            if doc.s3_uri or doc.s3_key:
                s3_targets.append(doc.s3_uri or doc.s3_key)
        for turn in thread.turns.all():
            for artifact in (turn.artifacts or []):
                if isinstance(artifact, dict):
                    key_or_uri = artifact.get('s3_uri') or artifact.get('s3_key')
                    if key_or_uri:
                        s3_targets.append(str(key_or_uri))

        with transaction.atomic():
            Attachment.objects.filter(thread=thread).delete()
            RagDocument.objects.filter(thread=thread).delete()
            thread.delete()
            purge_langgraph_checkpoints([tid])

        if s3_targets:
            media_storage.get_media_storage().delete_objects(s3_targets)

        return _json_response(
            status=204,
            correlation_id=correlation_id,
            signed_cookie=signed_cookie,
        )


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

        workspace_access_token = resolve_workspace_access_token(hub_user)
        runner = TurnRunner(
            catalog_provider=get_models_catalog,
            completion_streamer=stream_chat_completion,
        )
        try:
            prepared = runner.prepare_turn(
                hub_user=hub_user,
                payload={**data, 'agent_id': agent_id, 'message': message},
                correlation_id=correlation_id,
                workspace_access_token=workspace_access_token,
            )
        except TurnValidationError as exc:
            return _error_response(
                code=exc.code,
                message=exc.message,
                status=exc.status,
                correlation_id=correlation_id,
                signed_cookie=signed_cookie,
                error_class=exc.error_class,
                suggested_fallback_model_id=exc.suggested_fallback_model_id,
                extra=exc.extra,
            )

        def event_stream():
            for event in runner.stream_turn(prepared, correlation_id=correlation_id):
                yield _sse_frame(event)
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
        hub_user, signed_cookie = resolve_or_create_visitor(request)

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
            owner=hub_user,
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
        hub_user, signed_cookie = resolve_or_create_visitor(request)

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
        audio_filename = audio_file.name or 'voice-input.webm'
        try:
            reserved_usd = check_and_reserve_budget(user_id=str(hub_user.id))
        except BudgetExceededError as exc:
            ollama_fallback = find_ollama_fallback(get_models_catalog())
            return _error_response(
                code='BUDGET_CAP_EXCEEDED',
                message=str(exc),
                status=402,
                correlation_id=correlation_id,
                signed_cookie=signed_cookie,
                error_class='permanent',
                suggested_fallback_model_id=ollama_fallback,
                extra={
                    'budget': exc.budget_snapshot,
                    'breached_scope': exc.breached_scope,
                },
            )

        try:
            result = multimodal.transcribe_audio(
                audio_bytes=raw_bytes,
                filename=audio_filename,
                mime_type=mime_type,
            )
            settle_budget_spend(
                user_id=str(hub_user.id),
                reserved_usd=reserved_usd,
                actual_usd=result.get('cost_usd', reserved_usd),
            )
        except multimodal.SttUnavailableError as exc:
            settle_budget_spend(user_id=str(hub_user.id), reserved_usd=reserved_usd, actual_usd=0)
            return _error_response(
                code='STT_UNAVAILABLE',
                message=str(exc),
                status=503,
                correlation_id=correlation_id,
                signed_cookie=signed_cookie,
                error_class='degraded',
            )
        except Exception as exc:
            settle_budget_spend(user_id=str(hub_user.id), reserved_usd=reserved_usd, actual_usd=0)
            return _error_response(
                code='STT_PROVIDER_ERROR',
                message=str(exc) or 'Speech-to-text transcription failed.',
                status=502,
                correlation_id=correlation_id,
                signed_cookie=signed_cookie,
                error_class='transient',
            )

        audio_dto = multimodal.store_uploaded_image(
            filename=audio_filename,
            mime_type=mime_type,
            raw_bytes=raw_bytes,
            owner=hub_user,
            kind=Attachment.KIND_AUDIO,
        )
        enriched_result = {
            **result,
            'attachment_id': audio_dto['id'],
            's3_key': audio_dto['s3_key'],
            's3_uri': audio_dto['s3_uri'],
            'url': audio_dto['url'],
        }

        response = Response(enriched_result, status=200)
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
    """Read or update per-user editable Sheet rows (OAuth Google Sheets or Demo Sandbox)."""

    authentication_classes = []
    permission_classes = []

    def _get_or_init_sandbox_sheet(self, hub_user: HubUser) -> WorkspaceSheet:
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
        return sheet

    def _serialize(
        self,
        sheet: WorkspaceSheet,
        hub_user: HubUser,
        *,
        sheet_name: str | None = None,
        rows: list[dict] | None = None,
        spreadsheet_id: str | None = None,
    ) -> dict:
        mode = 'oauth' if get_workspace_status(hub_user)['connected'] else 'sandbox'
        payload: dict = {
            'sheet_name': sheet_name or sheet.sheet_name,
            'mode': mode,
            'rows': rows if rows is not None else sheet.rows,
            'updated_at': sheet.updated_at.isoformat(),
        }
        if spreadsheet_id:
            payload['spreadsheet_id'] = spreadsheet_id
        return payload

    def get(self, request):
        correlation_id = _correlation_id_from(request)
        hub_user, signed_cookie = resolve_or_create_visitor(request)
        sheet = self._get_or_init_sandbox_sheet(hub_user)
        token = resolve_workspace_access_token(hub_user)
        requested_id = str(request.query_params.get('spreadsheet_id') or '').strip() or None
        if token:
            try:
                live = read_google_sheet(
                    token,
                    spreadsheet_id=requested_id,
                    http_requester=workspace_http_request,
                )
                return _json_response(
                    self._serialize(
                        sheet,
                        hub_user,
                        sheet_name=live['sheet_name'],
                        rows=live['rows'],
                        spreadsheet_id=live.get('spreadsheet_id'),
                    ),
                    status=200,
                    correlation_id=correlation_id,
                    signed_cookie=signed_cookie,
                )
            except Exception:
                pass

        return _json_response(
            self._serialize(sheet, hub_user),
            status=200,
            correlation_id=correlation_id,
            signed_cookie=signed_cookie,
        )

    def put(self, request):
        correlation_id = _correlation_id_from(request)
        hub_user, signed_cookie = resolve_or_create_visitor(request)
        data = request.data if isinstance(request.data, dict) else {}
        cleaned_rows = _sanitize_sheet_rows(data.get('rows'))
        if cleaned_rows is None:
            return _error_response(
                code='INVALID_SHEET_ROWS',
                message='rows must be a list of sheet row objects.',
                status=400,
                correlation_id=correlation_id,
                signed_cookie=signed_cookie,
            )

        sheet_name = str(data.get('sheet_name') or 'Q4_AI_Hub_Tracker').strip()[:150] or 'Q4_AI_Hub_Tracker'
        spreadsheet_id = str(data.get('spreadsheet_id') or '').strip() or None
        token = resolve_workspace_access_token(hub_user)
        if token:
            try:
                if not spreadsheet_id:
                    live = read_google_sheet(token, http_requester=workspace_http_request)
                    spreadsheet_id = live.get('spreadsheet_id')
                if spreadsheet_id:
                    write_google_sheet_rows(
                        token,
                        spreadsheet_id,
                        cleaned_rows,
                        http_requester=workspace_http_request,
                    )
            except Exception:
                pass

        sheet, _ = WorkspaceSheet.objects.update_or_create(
            owner=hub_user,
            defaults={
                'sheet_name': sheet_name,
                'rows': cleaned_rows,
            },
        )
        return _json_response(
            self._serialize(sheet, hub_user, spreadsheet_id=spreadsheet_id),
            status=200,
            correlation_id=correlation_id,
            signed_cookie=signed_cookie,
        )

    def post(self, request):
        correlation_id = _correlation_id_from(request)
        hub_user, signed_cookie = resolve_or_create_visitor(request)
        data = request.data if isinstance(request.data, dict) else {}
        raw_row = data.get('row') if isinstance(data.get('row'), dict) else data
        cleaned_list = _sanitize_sheet_rows([raw_row]) if isinstance(raw_row, dict) else None
        if not cleaned_list:
            return _error_response(
                code='INVALID_SHEET_ROW',
                message='row must be a valid sheet row object.',
                status=400,
                correlation_id=correlation_id,
                signed_cookie=signed_cookie,
            )
        new_row = cleaned_list[0]
        sheet = self._get_or_init_sandbox_sheet(hub_user)
        token = resolve_workspace_access_token(hub_user)
        requested_id = str(data.get('spreadsheet_id') or '').strip() or None
        if token:
            try:
                live = read_google_sheet(
                    token,
                    spreadsheet_id=requested_id,
                    http_requester=workspace_http_request,
                )
                target_id = live.get('spreadsheet_id')
                if target_id:
                    headers = list(live['rows'][0].keys()) if live['rows'] else list(new_row.keys())
                    append_google_sheet_row(
                        token,
                        target_id,
                        new_row,
                        headers=headers,
                        http_requester=workspace_http_request,
                    )
                    updated_live = read_google_sheet(
                        token,
                        spreadsheet_id=target_id,
                        http_requester=workspace_http_request,
                    )
                    return _json_response(
                        self._serialize(
                            sheet,
                            hub_user,
                            sheet_name=live['sheet_name'],
                            rows=updated_live['rows'],
                            spreadsheet_id=target_id,
                        ),
                        status=201,
                        correlation_id=correlation_id,
                        signed_cookie=signed_cookie,
                    )
            except Exception:
                pass

        sheet.rows = [*list(sheet.rows or []), new_row]
        sheet.save(update_fields=['rows', 'updated_at'])
        return _json_response(
            self._serialize(sheet, hub_user),
            status=201,
            correlation_id=correlation_id,
            signed_cookie=signed_cookie,
        )

    def patch(self, request):
        correlation_id = _correlation_id_from(request)
        hub_user, signed_cookie = resolve_or_create_visitor(request)
        data = request.data if isinstance(request.data, dict) else {}
        row_id = data.get('row_id')
        updates = data.get('updates') if isinstance(data.get('updates'), dict) else None
        if row_id is None or not updates:
            return _error_response(
                code='INVALID_PATCH_PAYLOAD',
                message='row_id and updates object are required.',
                status=400,
                correlation_id=correlation_id,
                signed_cookie=signed_cookie,
            )

        sheet = self._get_or_init_sandbox_sheet(hub_user)
        token = resolve_workspace_access_token(hub_user)
        requested_id = str(data.get('spreadsheet_id') or '').strip() or None
        if token:
            try:
                live = read_google_sheet(
                    token,
                    spreadsheet_id=requested_id,
                    http_requester=workspace_http_request,
                )
                target_id = live.get('spreadsheet_id')
                if target_id:
                    updated_rows = [
                        {**r, **updates} if str(r.get('id')) == str(row_id) else r
                        for r in live['rows']
                    ]
                    write_google_sheet_rows(
                        token,
                        target_id,
                        updated_rows,
                        http_requester=workspace_http_request,
                    )
                    return _json_response(
                        self._serialize(
                            sheet,
                            hub_user,
                            sheet_name=live['sheet_name'],
                            rows=updated_rows,
                            spreadsheet_id=target_id,
                        ),
                        status=200,
                        correlation_id=correlation_id,
                        signed_cookie=signed_cookie,
                    )
            except Exception:
                pass

        sheet.rows = [
            {**r, **updates} if str(r.get('id')) == str(row_id) else r
            for r in (sheet.rows or [])
        ]
        sheet.save(update_fields=['rows', 'updated_at'])
        return _json_response(
            self._serialize(sheet, hub_user),
            status=200,
            correlation_id=correlation_id,
            signed_cookie=signed_cookie,
        )

    def delete(self, request):
        correlation_id = _correlation_id_from(request)
        hub_user, signed_cookie = resolve_or_create_visitor(request)
        data = request.data if isinstance(request.data, dict) else {}
        row_id = request.query_params.get('row_id') or data.get('row_id')
        if row_id is None:
            return _error_response(
                code='MISSING_ROW_ID',
                message='row_id is required to delete a sheet row.',
                status=400,
                correlation_id=correlation_id,
                signed_cookie=signed_cookie,
            )

        sheet = self._get_or_init_sandbox_sheet(hub_user)
        token = resolve_workspace_access_token(hub_user)
        requested_id = str(
            request.query_params.get('spreadsheet_id') or data.get('spreadsheet_id') or ''
        ).strip() or None
        if token:
            try:
                live = read_google_sheet(
                    token,
                    spreadsheet_id=requested_id,
                    http_requester=workspace_http_request,
                )
                target_id = live.get('spreadsheet_id')
                if target_id:
                    remaining_rows = [r for r in live['rows'] if str(r.get('id')) != str(row_id)]
                    write_google_sheet_rows(
                        token,
                        target_id,
                        remaining_rows,
                        http_requester=workspace_http_request,
                    )
                    return _json_response(
                        self._serialize(
                            sheet,
                            hub_user,
                            sheet_name=live['sheet_name'],
                            rows=remaining_rows,
                            spreadsheet_id=target_id,
                        ),
                        status=200,
                        correlation_id=correlation_id,
                        signed_cookie=signed_cookie,
                    )
            except Exception:
                pass

        sheet.rows = [r for r in (sheet.rows or []) if str(r.get('id')) != str(row_id)]
        sheet.save(update_fields=['rows', 'updated_at'])
        return _json_response(
            self._serialize(sheet, hub_user),
            status=200,
            correlation_id=correlation_id,
            signed_cookie=signed_cookie,
        )


def _format_file_size(num_bytes: int) -> str:
    if num_bytes >= 1024 * 1024:
        return f'{num_bytes / (1024 * 1024):.1f} MB'
    return f'{max(1, round(num_bytes / 1024))} KB'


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
            return _error_response(
                code='MISSING_FILE',
                message='A PDF file is required in form field "file".',
                status=400,
                correlation_id=correlation_id,
                signed_cookie=signed_cookie,
            )

        filename = str(getattr(uploaded_file, 'name', '') or 'document.pdf')
        content_type = str(getattr(uploaded_file, 'content_type', '') or '')
        if not (filename.lower().endswith('.pdf') or content_type == 'application/pdf'):
            return _error_response(
                code='UNSUPPORTED_FILE_TYPE',
                message='Only PDF files are supported for RAG indexing.',
                status=400,
                correlation_id=correlation_id,
                signed_cookie=signed_cookie,
            )

        raw_pdf_bytes = uploaded_file.read()
        size_label = _format_file_size(int(getattr(uploaded_file, 'size', 0) or len(raw_pdf_bytes)))
        requested_store = str(request.data.get('vector_store') or '').strip() or None
        store = get_vector_store(provider=requested_store)
        doc = RagDocument.objects.create(
            owner=hub_user,
            name=filename[:255],
            pages=1,
            chunks=0,
            size=size_label,
            status=RagDocument.STATUS_INDEXING,
            vector_store=store.provider_name[:32],
            content_chunks=[],
        )

        stored_media = multimodal.store_rag_document(
            doc=doc,
            owner=hub_user,
            filename=filename,
            raw_bytes=raw_pdf_bytes,
        )
        presigned_url = stored_media['url']

        run = Run.objects.create(
            id_correlation=correlation_id,
            owner=hub_user,
            agent_id='general',
            run_kind=Run.KIND_RAG_INGEST,
            status=Run.STATUS_QUEUED,
            progress_metadata={'stage': 'queued', 'percent': 0},
            result_pointers={
                'rag_document_id': str(doc.id),
                's3_key': doc.s3_key,
                's3_uri': doc.s3_uri,
            },
        )
        process_rag_document_task.delay(
            run_id=str(run.run_id),
            doc_id=str(doc.id),
            vector_store_provider=requested_store,
        )

        return _json_response(
            {
                'run_id': str(run.run_id),
                'id_correlation': correlation_id,
                'status': run.status,
                'run_kind': run.run_kind,
                'poll_url': f'/api/runs/{run.run_id}',
                'document': {
                    'id': str(doc.id),
                    'name': doc.name,
                    'pages': doc.pages,
                    'chunks': doc.chunks,
                    'size': doc.size,
                    'status': doc.status,
                    's3_key': doc.s3_key,
                    's3_uri': doc.s3_uri,
                    'url': presigned_url,
                },
            },
            status=202,
            correlation_id=correlation_id,
            signed_cookie=signed_cookie,
        )


def _check_postgres_health() -> dict[str, str]:
    try:
        with connection.cursor() as cursor:
            cursor.execute('SELECT 1')
            cursor.fetchone()
        return {'status': 'ok'}
    except Exception as exc:
        return {'status': 'error', 'detail': str(sanitize_payload(str(exc)))}


def _check_redis_health() -> dict[str, str]:
    redis_url = str(getattr(settings, 'REDIS_URL', '') or '').strip()
    if not redis_url:
        return {'status': 'error', 'detail': 'ENV_REDIS_URL is not configured'}
    try:
        client = redis.from_url(redis_url, socket_connect_timeout=2, socket_timeout=2)
        client.ping()
        return {'status': 'ok'}
    except Exception as exc:
        return {'status': 'error', 'detail': str(sanitize_payload(str(exc)))}


def _serialize_run(run: Run) -> dict:
    error_payload = None
    if run.error_class or run.error_code or run.error_message:
        error_payload = {
            'code': run.error_code or 'RUN_FAILED',
            'message': run.error_message or 'Run failed.',
            'error_class': run.error_class or Run.ERROR_PERMANENT,
        }
    return {
        'run_id': str(run.run_id),
        'id_correlation': run.id_correlation,
        'run_kind': run.run_kind,
        'status': run.status,
        'agent_id': run.agent_id,
        'model_id': run.model_id,
        'thread_id': str(run.thread_id) if run.thread_id else None,
        'turn_id': str(run.turn_id) if run.turn_id else None,
        'input_tokens': run.input_tokens,
        'output_tokens': run.output_tokens,
        'total_tokens': run.total_tokens,
        'cost_usd': str(run.cost_usd),
        'latency_ms': run.latency_ms,
        'progress': run.progress_metadata or {},
        'result': run.result_pointers or {},
        'error': error_payload,
        'created_at': run.created_at.isoformat(),
        'started_at': run.started_at.isoformat() if run.started_at else None,
        'completed_at': run.completed_at.isoformat() if run.completed_at else None,
    }


class BulkEmailReportView(APIView):
    """Enqueue an asynchronous bulk Email Report job and return 202 Accepted with run_id."""

    authentication_classes = []
    permission_classes = []

    def post(self, request):
        correlation_id = _correlation_id_from(request)
        hub_user, signed_cookie = resolve_or_create_visitor(request)
        data = request.data if isinstance(request.data, dict) else {}

        raw_recipients = data.get('recipients')
        recipients = (
            [str(item).strip() for item in raw_recipients if str(item).strip()]
            if isinstance(raw_recipients, list)
            else []
        )
        subject = str(data.get('subject') or '').strip()
        body = str(data.get('body') or '').strip()

        if not recipients or not subject or not body:
            return _error_response(
                code='INVALID_BULK_EMAIL_REQUEST',
                message='recipients (non-empty list), subject, and body are required.',
                status=400,
                correlation_id=correlation_id,
                signed_cookie=signed_cookie,
            )

        run = Run.objects.create(
            id_correlation=correlation_id,
            owner=hub_user,
            agent_id=Thread.AGENT_EMAIL,
            run_kind=Run.KIND_BULK_EMAIL,
            status=Run.STATUS_QUEUED,
            progress_metadata={'stage': 'queued', 'percent': 0, 'total': len(recipients)},
        )
        send_bulk_email_report_task.delay(
            run_id=str(run.run_id),
            recipients=recipients,
            subject=subject,
            body=body,
        )
        return _json_response(
            {
                'run_id': str(run.run_id),
                'id_correlation': correlation_id,
                'status': run.status,
                'run_kind': run.run_kind,
                'poll_url': f'/api/runs/{run.run_id}',
            },
            status=202,
            correlation_id=correlation_id,
            signed_cookie=signed_cookie,
        )


class RunDetailView(APIView):
    """Retrieve durable Run status, progress metadata, classified errors, and result pointers."""

    authentication_classes = []
    permission_classes = []

    def get(self, request, run_id):
        correlation_id = _correlation_id_from(request)
        hub_user, signed_cookie = resolve_or_create_visitor(request)
        run = Run.objects.filter(run_id=run_id, owner=hub_user).first()
        if run is None:
            return _error_response(
                code='RUN_NOT_FOUND',
                message='Run not found.',
                status=404,
                correlation_id=correlation_id,
                signed_cookie=signed_cookie,
            )
        return _json_response(
            _serialize_run(run),
            status=200,
            correlation_id=correlation_id,
            signed_cookie=signed_cookie,
        )


class BudgetView(APIView):
    """Return canonical USD Budget Cap spend/limits alongside USD, EGP, and configured currencies."""

    authentication_classes = []
    permission_classes = []

    def get(self, request):
        correlation_id = _correlation_id_from(request)
        hub_user, signed_cookie = resolve_or_create_visitor(request)
        snapshot = build_budget_snapshot(user_id=str(hub_user.id))
        return _json_response(
            snapshot,
            status=200,
            correlation_id=correlation_id,
            signed_cookie=signed_cookie,
        )


class HealthView(APIView):
    """Readiness probe checking live Postgres and Redis connectivity."""

    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = []

    def get(self, request):
        correlation_id = _correlation_id_from(request)
        pg_check = _check_postgres_health()
        redis_check = _check_redis_health()
        all_ok = pg_check['status'] == 'ok' and redis_check['status'] == 'ok'
        return _json_response(
            {
                'status': 'ok' if all_ok else 'unhealthy',
                'id_correlation': correlation_id,
                'checks': {
                    'postgres': pg_check,
                    'redis': redis_check,
                },
            },
            status=200 if all_ok else 503,
            correlation_id=correlation_id,
        )
