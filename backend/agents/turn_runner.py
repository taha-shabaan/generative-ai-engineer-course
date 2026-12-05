import re
import time
import uuid
from collections.abc import Callable, Iterator
from dataclasses import dataclass, replace
from decimal import Decimal, InvalidOperation
from typing import Any

import structlog
from django.db import transaction
from django.utils import timezone

from ai_engine.context import RunContext
from ai_engine.llm import FREE_IMAGE_PROVIDERS, is_local_zero_cost_profile
from agents.budget import (
    BudgetExceededError,
    build_budget_exceeded_payload,
    check_and_reserve_budget,
    find_ollama_fallback,
    settle_budget_spend,
)
from agents.events.bus import EventBus, get_event_bus
from agents.identity import (
    GuestQuotaExceededError,
    assert_can_start_turn,
    consume_turn_quota,
)
from agents.llm_factory import stream_chat_completion
from agents.model_catalog import (
    find_suggested_fallback,
    get_agent_requirements,
    get_models_catalog,
)
from agents import multimodal
from agents.models import Attachment, HubUser, RagDocument, Run, Thread, Turn
from agents.observability import bind_run_context
from agents.queries.thread_summary import build_message_preview, sync_thread_summary_header

_logger = structlog.get_logger('agents.turn_runner')


class TurnValidationError(Exception):
    """Domain pre-flight error raised before SSE streaming begins."""

    def __init__(
        self,
        *,
        code: str,
        message: str,
        status: int,
        error_class: str = 'permanent',
        suggested_fallback_model_id: str | None = None,
        extra: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status
        self.error_class = error_class
        self.suggested_fallback_model_id = suggested_fallback_model_id
        self.extra = extra or {}


@dataclass(frozen=True)
class PreparedTurn:
    """Immutable state snapshot produced by TurnRunner.prepare_turn."""

    thread: Thread
    history: list[dict[str, str]]
    model_profile: dict[str, Any]
    suggested_fallback: str | None
    is_turn_one: bool
    assistant_turn_id: uuid.UUID
    run_id: uuid.UUID
    run_context: RunContext
    agent_id: str
    message: str
    toggles: dict[str, Any]
    location: dict[str, Any] | None
    attachment_ids: list[str]
    reserved_usd: Decimal = Decimal('0.000000')


def serialize_turn(turn: Turn) -> dict[str, Any]:
    """Serialize a Turn ORM row into the frontend TurnDto shape with on-read presigned media URLs."""
    hydrated_artifacts = [
        multimodal.hydrate_artifact_media(item) if isinstance(item, dict) else item
        for item in (turn.artifacts or [])
    ]
    return {
        'id': str(turn.id),
        'role': turn.role,
        'content': turn.content,
        'model_id': turn.model_profile_id,
        'model_name': turn.model_name,
        'model_tier': turn.model_tier,
        'latency_ms': turn.latency_ms,
        'toggles': turn.toggles,
        'artifacts': hydrated_artifacts,
        'created_at': turn.created_at.isoformat(),
    }


def refine_thread_title(first_message: str, assistant_reply: str = '') -> str:
    """Refine a Turn-1 message into a concise 4-6 word summary title."""
    _ = assistant_reply
    cleaned = re.sub(r'\s+', ' ', first_message).strip()
    if not cleaned:
        return 'New chat'
    words = [word.strip('.,!?;:"\'()[]{}') for word in cleaned.split(' ')]
    words = [word for word in words if word]
    if not words:
        return 'New chat'
    summary_words = words[:6]
    title = ' '.join(summary_words)
    if len(title) > 60:
        title = title[:57].rstrip() + '...'
    return title[0].upper() + title[1:] if len(title) > 1 else title.upper()


class TurnRunner:
    """Deep module owning Turn pre-flight, persistence, streaming, and title refinement."""

    def __init__(
        self,
        *,
        catalog_provider: Callable[[], dict[str, Any]] = get_models_catalog,
        completion_streamer: Callable[..., Iterator[dict[str, Any]]] = stream_chat_completion,
        title_refiner: Callable[[str, str], str] = refine_thread_title,
        event_bus: EventBus | None = None,
    ) -> None:
        self._catalog_provider = catalog_provider
        self._completion_streamer = completion_streamer
        self._title_refiner = title_refiner
        self._event_bus = event_bus

    def prepare_turn(
        self,
        *,
        hub_user: HubUser,
        payload: dict[str, Any],
        correlation_id: str = '',
        workspace_access_token: str | None = None,
    ) -> PreparedTurn:
        """Validate thread, Guest Sandbox quota, and Model Profile; persist user Turn."""
        agent_id = str(payload.get('agent_id') or '').strip()
        message = str(payload.get('message') or '').strip()
        if not agent_id or not message:
            raise TurnValidationError(
                code='INVALID_REQUEST',
                message='Both agent_id and message are required.',
                status=400,
            )

        thread_id = payload.get('thread_id')
        thread: Thread | None = None
        if thread_id:
            thread = Thread.objects.filter(thread_id=thread_id, owner=hub_user).first()
            if thread is None:
                raise TurnValidationError(
                    code='THREAD_NOT_FOUND',
                    message='Thread not found.',
                    status=404,
                )
            if thread.agent_id != agent_id:
                raise TurnValidationError(
                    code='IMMUTABLE_AGENT_BINDING',
                    message='A Thread cannot change its Specialized Agent after creation.',
                    status=400,
                )

        try:
            assert_can_start_turn(hub_user, is_new_thread=(thread is None))
        except GuestQuotaExceededError as exc:
            raise TurnValidationError(
                code='RATE_LIMITED',
                message=str(exc),
                status=429,
                error_class='transient',
            ) from exc

        raw_attachment_ids = payload.get('attachment_ids')
        attachment_ids = (
            [str(item).strip() for item in raw_attachment_ids if str(item).strip()]
            if isinstance(raw_attachment_ids, list)
            else []
        )

        model_id = str(payload.get('model_id') or payload.get('model_profile_id') or '').strip()
        catalog = self._catalog_provider()
        model_profile, suggested_fallback = self._validate_model_profile(
            catalog=catalog,
            model_id=model_id,
            agent_id=agent_id,
        )

        reserved_usd = Decimal('0.000000')
        if not self._is_zero_cost_turn(agent_id=agent_id, model_profile=model_profile):
            reqs = get_agent_requirements(agent_id)
            ollama_fallback = find_ollama_fallback(
                catalog,
                requires_tools=reqs['tools'],
                requires_vision=reqs['vision'],
            )
            try:
                reserved_usd = check_and_reserve_budget(user_id=str(hub_user.id))
            except BudgetExceededError as exc:
                raise TurnValidationError(
                    **build_budget_exceeded_payload(
                        exc,
                        suggested_fallback_model_id=ollama_fallback,
                    )
                ) from exc

        toggles = payload.get('toggles') if isinstance(payload.get('toggles'), dict) else {}
        location = payload.get('location') if isinstance(payload.get('location'), dict) else None

        with transaction.atomic():
            if thread is None:
                thread = Thread.objects.create(
                    owner=hub_user,
                    agent_id=agent_id,
                    title=message[:48] or 'New chat',
                    is_title_custom=False,
                    last_model_profile_id=model_id,
                )
                is_turn_one = True
                sync_thread_summary_header(thread)
            else:
                is_turn_one = thread.turns.count() == 0
                if is_turn_one and not thread.is_title_custom:
                    thread.title = message[:48] or 'New chat'
                thread.last_model_profile_id = model_id
                thread.save(update_fields=['title', 'last_model_profile_id', 'updated_at'])
                if is_turn_one:
                    sync_thread_summary_header(thread)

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

            if attachment_ids:
                Attachment.objects.filter(owner=hub_user, id__in=attachment_ids).update(thread=thread)
                rag_uuids: list[uuid.UUID] = []
                for raw_id in attachment_ids:
                    try:
                        rag_uuids.append(uuid.UUID(str(raw_id)))
                    except (ValueError, TypeError):
                        continue
                if rag_uuids:
                    RagDocument.objects.filter(owner=hub_user, id__in=rag_uuids).update(thread=thread)

            consume_turn_quota(hub_user)

            run_id = uuid.uuid4()
            Run.objects.create(
                run_id=run_id,
                id_correlation=correlation_id or f'cor_{uuid.uuid4().hex[:12]}',
                owner=hub_user,
                thread=thread,
                agent_id=agent_id,
                model_id=model_profile['id'],
                run_kind=Run.KIND_TURN,
                status=Run.STATUS_QUEUED,
            )

        is_authenticated = hub_user.owner_type != HubUser.OWNER_PUBLIC
        visitor_id = hub_user.visitor_id or str(hub_user.id)
        run_context = RunContext(
            run_id=str(run_id),
            id_correlation=correlation_id,
            thread_id=str(thread.thread_id),
            agent_id=agent_id,
            model_profile=model_profile,
            visitor_id=visitor_id,
            is_authenticated=is_authenticated,
            is_guest_sandbox=not is_authenticated,
            toggles=toggles,
            attachment_ids=tuple(attachment_ids),
            workspace_access_token=workspace_access_token,
            raw_location=location,
        )
        bind_run_context(run_id=run_context.run_id, id_correlation=run_context.id_correlation)

        return PreparedTurn(
            thread=thread,
            history=history,
            model_profile=model_profile,
            suggested_fallback=suggested_fallback,
            is_turn_one=is_turn_one,
            assistant_turn_id=uuid.uuid4(),
            run_id=run_id,
            run_context=run_context,
            agent_id=agent_id,
            message=message,
            toggles=toggles,
            location=location,
            attachment_ids=attachment_ids,
            reserved_usd=reserved_usd,
        )

    def stream_turn(
        self,
        prepared: PreparedTurn,
        *,
        correlation_id: str,
    ) -> Iterator[dict[str, Any]]:
        """Execute completion streaming, persist assistant Turn, and yield turn events."""
        start_ts = time.monotonic()
        run_context = prepared.run_context
        if correlation_id and run_context.id_correlation != correlation_id:
            run_context = replace(run_context, id_correlation=correlation_id)
        bind_run_context(run_id=run_context.run_id, id_correlation=run_context.id_correlation)

        Run.objects.filter(run_id=prepared.run_id).update(
            status=Run.STATUS_RUNNING,
            started_at=timezone.now(),
        )

        _logger.info(
            'run.started',
            str_workflow_id=f'agents.{prepared.agent_id}.turn',
            str_step_id='stream_turn',
            str_status='started',
            thread_id=str(prepared.thread.thread_id),
            model_id=prepared.model_profile.get('id', ''),
        )

        yield {
            'type': 'turn.started',
            'thread_id': str(prepared.thread.thread_id),
            'turn_id': str(prepared.assistant_turn_id),
            'run_id': str(prepared.run_id),
            'id_correlation': correlation_id,
        }

        chunks: list[str] = []
        artifacts: list[dict[str, Any]] = []
        input_tokens = 0
        output_tokens = 0
        cost_usd = Decimal('0.000000')

        try:
            for event in self._completion_streamer(
                run_context=run_context,
                model_profile=prepared.model_profile,
                agent_id=prepared.agent_id,
                message=prepared.message,
                history=prepared.history,
                toggles=prepared.toggles,
                location=prepared.location,
                attachment_ids=prepared.attachment_ids,
            ):
                event_type = event.get('type')
                if event_type == 'token.delta':
                    delta = str(event.get('delta', ''))
                    if delta:
                        chunks.append(delta)
                        yield {'type': 'token.delta', 'delta': delta}
                elif event_type == 'artifact.ready':
                    artifact = event.get('artifact')
                    if isinstance(artifact, dict):
                        canonical = multimodal.canonicalize_artifact_for_storage(artifact)
                        artifacts.append(canonical)
                        yield {
                            'type': 'artifact.ready',
                            'artifact': multimodal.hydrate_artifact_media(canonical),
                        }
                elif event_type == 'usage':
                    input_tokens += max(0, int(event.get('input_tokens') or 0))
                    output_tokens += max(0, int(event.get('output_tokens') or 0))
                    raw_cost = event.get('cost_usd')
                    if raw_cost is not None:
                        try:
                            cost_usd += Decimal(str(raw_cost))
                        except (InvalidOperation, ValueError):
                            _logger.warning(
                                'turn.usage_cost_parse_failed',
                                raw_cost=str(raw_cost),
                            )
        except Exception as exc:
            if not self._is_zero_cost_turn(
                agent_id=prepared.agent_id,
                model_profile=prepared.model_profile,
            ):
                settle_budget_spend(
                    user_id=str(prepared.thread.owner_id),
                    reserved_usd=prepared.reserved_usd,
                    actual_usd=cost_usd,
                )
            failure_latency_ms = max(1, int((time.monotonic() - start_ts) * 1000))
            error_message = str(exc) or 'LLM execution failed mid-stream.'
            Run.objects.filter(run_id=prepared.run_id).update(
                status=Run.STATUS_FAILED,
                latency_ms=failure_latency_ms,
                error_class=Run.ERROR_TRANSIENT,
                error_code='STREAM_EXECUTION_FAILED',
                error_message=error_message,
                completed_at=timezone.now(),
            )
            _logger.error(
                'run.failed',
                str_workflow_id=f'agents.{prepared.agent_id}.turn',
                str_step_id='stream_turn',
                str_status='failure',
                str_error_class='transient',
                str_error_code='STREAM_EXECUTION_FAILED',
                str_error_message=error_message,
                num_duration_ms=failure_latency_ms,
                thread_id=str(prepared.thread.thread_id),
            )
            yield {
                'type': 'turn.failed',
                'code': 'STREAM_EXECUTION_FAILED',
                'message': error_message,
                'error_class': 'transient',
                'suggested_fallback_model_id': prepared.suggested_fallback,
            }
            return

        latency_ms = max(1, int((time.monotonic() - start_ts) * 1000))
        full_content = ''.join(chunks)

        if self._is_zero_cost_turn(
            agent_id=prepared.agent_id,
            model_profile=prepared.model_profile,
        ):
            cost_usd = Decimal('0.000000')
        else:
            settle_budget_spend(
                user_id=str(prepared.thread.owner_id),
                reserved_usd=prepared.reserved_usd,
                actual_usd=cost_usd,
            )

        with transaction.atomic():
            locked_thread = Thread.objects.select_for_update().get(
                thread_id=prepared.thread.thread_id
            )
            assistant_turn = Turn.objects.create(
                id=prepared.assistant_turn_id,
                thread=locked_thread,
                role=Turn.ROLE_ASSISTANT,
                content=full_content,
                model_profile_id=prepared.model_profile['id'],
                model_name=prepared.model_profile['name'],
                model_tier=prepared.model_profile['tier'],
                latency_ms=latency_ms,
                toggles=prepared.toggles,
                artifacts=artifacts,
            )

            Run.objects.filter(run_id=prepared.run_id).update(
                status=Run.STATUS_SUCCEEDED,
                turn=assistant_turn,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                total_tokens=input_tokens + output_tokens,
                cost_usd=cost_usd,
                latency_ms=latency_ms,
                completed_at=timezone.now(),
            )

            refined_title: str | None = None
            update_fields = ['updated_at', 'aggregate_version']
            if prepared.is_turn_one and not locked_thread.is_title_custom:
                refined_title = self._title_refiner(prepared.message, full_content)
                locked_thread.title = refined_title
                update_fields.append('title')
            locked_thread.aggregate_version = (locked_thread.aggregate_version or 1) + 1
            locked_thread.save(update_fields=update_fields)
            sync_thread_summary_header(locked_thread)

            turn_count = locked_thread.turns.count()
            bus = self._event_bus or get_event_bus()
            bus.publish(
                'agents.turn.completed',
                aggregate_type='thread',
                aggregate_id=str(locked_thread.thread_id),
                id_correlation=(
                    prepared.run_context.id_correlation or f'cor_{prepared.run_id.hex[:12]}'
                ),
                aggregate_version=locked_thread.aggregate_version,
                payload={
                    'thread_id': str(locked_thread.thread_id),
                    'turn_id': str(assistant_turn.id),
                    'owner_id': str(locked_thread.owner_id),
                    'agent_id': prepared.agent_id,
                    'role': assistant_turn.role,
                    'content_preview': build_message_preview(full_content),
                    'turn_contents': [prepared.message, full_content],
                    'turn_count': turn_count,
                    'model_profile_id': prepared.model_profile['id'],
                    'aggregate_version': locked_thread.aggregate_version,
                },
            )

        _logger.info(
            'run.completed',
            str_workflow_id=f'agents.{prepared.agent_id}.turn',
            str_step_id='stream_turn',
            str_status='success',
            num_duration_ms=latency_ms,
            thread_id=str(prepared.thread.thread_id),
            turn_id=str(assistant_turn.id),
        )
        completed_event: dict[str, Any] = {
            'type': 'turn.completed',
            'thread_id': str(prepared.thread.thread_id),
            'turn': serialize_turn(assistant_turn),
        }
        if refined_title:
            completed_event['refined_title'] = refined_title
        yield completed_event

    def _validate_model_profile(
        self,
        *,
        catalog: dict[str, Any],
        model_id: str,
        agent_id: str,
    ) -> tuple[dict[str, Any], str | None]:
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
            if model_id.startswith(('ollama/', 'local/')):
                raise TurnValidationError(
                    code='LOCAL_RUNTIME_OFFLINE',
                    message='Local LLM runtime is offline. Start Ollama/LM Studio/vLLM or switch to a Cloud model.',
                    status=503,
                    error_class='transient',
                    suggested_fallback_model_id=suggested_fallback,
                )
            raise TurnValidationError(
                code='UNKNOWN_MODEL',
                message=f'Unknown model_id: {model_id}',
                status=400,
                suggested_fallback_model_id=suggested_fallback,
            )

        if model_profile.get('tier') == 'local' and local_status == 'offline':
            raise TurnValidationError(
                code='LOCAL_RUNTIME_OFFLINE',
                message='Local LLM runtime is offline. Switch to a Cloud model to continue.',
                status=503,
                error_class='transient',
                suggested_fallback_model_id=suggested_fallback,
            )

        if not model_profile.get('available', False):
            raise TurnValidationError(
                code='MODEL_UNAVAILABLE',
                message=f"Model '{model_profile['name']}' is not configured on the server.",
                status=400,
                suggested_fallback_model_id=suggested_fallback,
            )

        caps = model_profile.get('capabilities', {})
        missing_caps = []
        if requires_tools and not caps.get('tools', False):
            missing_caps.append('tools')
        if requires_vision and not caps.get('vision', False):
            missing_caps.append('vision')

        if missing_caps:
            raise TurnValidationError(
                code='CAPABILITY_MISMATCH',
                message=(
                    f"Model '{model_profile['name']}' lacks required capability "
                    f"({', '.join(missing_caps)}) for the {agent_id} agent."
                ),
                status=400,
                suggested_fallback_model_id=suggested_fallback,
            )

        return model_profile, suggested_fallback

    @staticmethod
    def _is_zero_cost_turn(*, agent_id: str, model_profile: dict[str, Any]) -> bool:
        if agent_id == 'image':
            image_provider = str(multimodal.get_configured_image_provider() or '').strip().lower()
            return image_provider in FREE_IMAGE_PROVIDERS
        return is_local_zero_cost_profile(model_profile)
