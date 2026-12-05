"""PostgreSQL Transactional Outbox EventBus, lease-locked sweeper, and consumer runner."""

from __future__ import annotations

import random
import uuid
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import timedelta
from typing import Any

import sentry_sdk
from django.conf import settings
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from agents.events.registry import (
    SCHEMA_VERSION_V1,
    DomainEventEnvelope,
    EventValidationError,
    validate_and_sanitize_event,
)
from agents.models import DeadLetterEvent, OutboxEvent, ProcessedEvent
from agents.observability import bind_run_context, clear_run_context, get_logger, sanitize_payload

_logger = get_logger('agents.events.bus')

MAX_CONSUMER_RETRIES = 3
STALE_LOCK_SECONDS = 300
DEFAULT_PRUNE_DAYS = 30

ConsumerHandler = Callable[[DomainEventEnvelope], None]
_CONSUMERS: dict[str, dict[str, ConsumerHandler]] = {}
_EAGER_EVENT_BUS: ContextVar[bool | None] = ContextVar('eager_event_bus', default=None)


class TransientEventError(Exception):
    """Retryable consumer error (network timeout, 429/503, temporary S3 outage)."""


class PermanentEventError(Exception):
    """Non-retryable consumer error that dead-letters immediately."""


def compute_retry_delay_seconds(
    attempt: int,
    *,
    base_ms: int = 1000,
    max_wait_ms: int = 60000,
) -> float:
    """Compute exponential backoff with jitter per Global Rules 4.2."""
    jitter_ms = random.uniform(0, base_ms * 0.2)
    wait_ms = min(base_ms * (2 ** max(0, attempt)) + jitter_ms, max_wait_ms)
    return wait_ms / 1000.0


def register_consumer(event_type: str, consumer_name: str, handler: ConsumerHandler) -> None:
    """Subscribe a named, isolated consumer handler to a Domain Event type."""
    _CONSUMERS.setdefault(event_type, {})[consumer_name] = handler


def get_consumers_for_event(event_type: str) -> dict[str, ConsumerHandler]:
    """Return a shallow copy of registered consumer handlers for event_type."""
    return dict(_CONSUMERS.get(event_type, {}))


@contextmanager
def temporary_consumer(
    event_type: str,
    consumer_name: str,
    handler: ConsumerHandler,
) -> Iterator[None]:
    """Register a consumer handler for the duration of a test block."""
    bucket = _CONSUMERS.setdefault(event_type, {})
    previous = bucket.get(consumer_name)
    bucket[consumer_name] = handler
    try:
        yield
    finally:
        if previous is None:
            bucket.pop(consumer_name, None)
            if not bucket:
                _CONSUMERS.pop(event_type, None)
        else:
            bucket[consumer_name] = previous


@contextmanager
def use_eager_event_bus(enabled: bool = True) -> Iterator[None]:
    """Enable or disable synchronous eager EventBus dispatch within the current context."""
    token = _EAGER_EVENT_BUS.set(enabled)
    try:
        yield
    finally:
        _EAGER_EVENT_BUS.reset(token)


def is_eager_event_bus() -> bool:
    """Return whether eager EventBus dispatch is active."""
    ctx_value = _EAGER_EVENT_BUS.get()
    if ctx_value is not None:
        return ctx_value
    return bool(getattr(settings, 'OUTBOX_EAGER_DISPATCH', False))


class EventBus:
    """Port for publishing validated, sanitized Domain Events to the Transactional Outbox."""

    def __init__(self, *, eager: bool | None = None) -> None:
        self._eager_override = eager

    @property
    def eager(self) -> bool:
        if self._eager_override is not None:
            return self._eager_override
        return is_eager_event_bus()

    def publish(
        self,
        event_type: str,
        *,
        aggregate_type: str,
        aggregate_id: str,
        id_correlation: str,
        payload: dict[str, Any],
        occurred_at=None,
        event_id: uuid.UUID | str | None = None,
        schema_version: str = SCHEMA_VERSION_V1,
    ) -> OutboxEvent:
        """Validate, sanitize, persist to OutboxEvent, and schedule on_commit or eager dispatch."""
        envelope = validate_and_sanitize_event(
            event_type=event_type,
            aggregate_type=aggregate_type,
            aggregate_id=aggregate_id,
            id_correlation=id_correlation,
            payload=payload,
            occurred_at=occurred_at,
            event_id=event_id,
            schema_version=schema_version,
        )

        outbox = OutboxEvent.objects.create(
            event_id=envelope.event_id,
            event_type=envelope.event_type,
            schema_version=envelope.schema_version,
            aggregate_type=envelope.aggregate_type,
            aggregate_id=envelope.aggregate_id,
            id_correlation=envelope.id_correlation,
            payload=envelope.payload,
            occurred_at=envelope.occurred_at,
            status=OutboxEvent.STATUS_PENDING,
        )

        if self.eager:
            dispatch_outbox_events(event_ids=[outbox.event_id], eager=True)
        else:
            from agents.tasks import dispatch_outbox_event_task

            event_id_str = str(outbox.event_id)
            transaction.on_commit(lambda eid=event_id_str: dispatch_outbox_event_task.delay(eid))

        return outbox


def get_event_bus(*, eager: bool | None = None) -> EventBus:
    """Factory returning an EventBus port configured for production or eager test mode."""
    return EventBus(eager=eager)


def claim_outbox_events(
    *,
    event_ids: Sequence[uuid.UUID | str] | None = None,
    batch_size: int = 100,
    stale_lock_seconds: int = STALE_LOCK_SECONDS,
) -> list[OutboxEvent]:
    """Claim pending or stale-locked outbox rows using SELECT ... FOR UPDATE SKIP LOCKED."""
    now = timezone.now()
    stale_cutoff = now - timedelta(seconds=stale_lock_seconds)

    with transaction.atomic():
        queryset = OutboxEvent.objects.select_for_update(skip_locked=True).filter(
            Q(status=OutboxEvent.STATUS_PENDING)
            | Q(status=OutboxEvent.STATUS_PUBLISHING, locked_at__lt=stale_cutoff)
        )
        if event_ids is not None:
            queryset = queryset.filter(event_id__in=list(event_ids))

        rows = list(queryset.order_by('created_at')[:batch_size])
        if not rows:
            return []

        claimed_ids = [row.event_id for row in rows]
        OutboxEvent.objects.filter(event_id__in=claimed_ids).update(
            status=OutboxEvent.STATUS_PUBLISHING,
            locked_at=now,
        )
        for row in rows:
            row.status = OutboxEvent.STATUS_PUBLISHING
            row.locked_at = now
        return rows


def _record_dead_letter(
    *,
    event_id: uuid.UUID,
    consumer_name: str,
    event_type: str,
    id_correlation: str,
    error_class: str,
    error_code: str,
    error_message: str,
    retry_count: int,
    payload_snapshot: dict[str, Any],
    exc: Exception,
) -> DeadLetterEvent:
    sanitized_snapshot = sanitize_payload(payload_snapshot)
    dlq, _ = DeadLetterEvent.objects.update_or_create(
        event_id=event_id,
        consumer_name=consumer_name,
        defaults={
            'event_type': event_type,
            'id_correlation': id_correlation,
            'error_class': error_class,
            'error_code': error_code[:64],
            'error_message': error_message,
            'retry_count': retry_count,
            'payload_snapshot': sanitized_snapshot,
            'status': DeadLetterEvent.STATUS_OPEN,
            'replayed_at': None,
        },
    )
    _logger.error(
        'outbox.consumer.dead_lettered',
        id_correlation=id_correlation,
        event_id=str(event_id),
        consumer_name=consumer_name,
        event_type=event_type,
        str_error_class=error_class,
        str_error_code=error_code,
        str_error_message=error_message,
        retry_count=retry_count,
    )
    sentry_sdk.set_tag('id_correlation', id_correlation)
    sentry_sdk.capture_exception(exc)
    return dlq


def dispatch_outbox_events(
    *,
    event_ids: Sequence[uuid.UUID | str] | None = None,
    batch_size: int = 100,
    eager: bool = False,
) -> int:
    """Lease pending/stale outbox events and fan out one isolated task per subscribed consumer."""
    rows = claim_outbox_events(event_ids=event_ids, batch_size=batch_size)
    if not rows:
        return 0

    from agents.tasks import consume_outbox_event_task

    dispatched_count = 0
    for row in rows:
        try:
            validate_and_sanitize_event(
                event_type=row.event_type,
                aggregate_type=row.aggregate_type,
                aggregate_id=row.aggregate_id,
                id_correlation=row.id_correlation,
                payload=row.payload,
                occurred_at=row.occurred_at,
                event_id=row.event_id,
                schema_version=row.schema_version,
            )
        except EventValidationError as exc:
            _record_dead_letter(
                event_id=row.event_id,
                consumer_name='__dispatcher__',
                event_type=row.event_type,
                id_correlation=row.id_correlation,
                error_class=DeadLetterEvent.ERROR_PERMANENT,
                error_code='INVALID_OUTBOX_EVENT',
                error_message=str(exc),
                retry_count=0,
                payload_snapshot=row.payload if isinstance(row.payload, dict) else {},
                exc=exc,
            )
            OutboxEvent.objects.filter(event_id=row.event_id).update(
                status=OutboxEvent.STATUS_DISPATCHED,
                dispatched_at=timezone.now(),
                locked_at=None,
            )
            dispatched_count += 1
            continue

        consumers = get_consumers_for_event(row.event_type)
        for consumer_name in consumers:
            if eager:
                consume_outbox_event(
                    event_id=str(row.event_id),
                    consumer_name=consumer_name,
                    eager=True,
                )
            else:
                consume_outbox_event_task.delay(
                    event_id=str(row.event_id),
                    consumer_name=consumer_name,
                )

        OutboxEvent.objects.filter(event_id=row.event_id).update(
            status=OutboxEvent.STATUS_DISPATCHED,
            dispatched_at=timezone.now(),
            locked_at=None,
        )
        dispatched_count += 1

    return dispatched_count


def consume_outbox_event(
    *,
    event_id: str | uuid.UUID,
    consumer_name: str,
    attempt: int = 0,
    max_retries: int = MAX_CONSUMER_RETRIES,
    eager: bool = False,
    retry_callback: Callable[[float, Exception], None] | None = None,
) -> str:
    """Execute one isolated consumer with ProcessedEvent idempotency, retries, and DLQ fallback."""
    outbox = OutboxEvent.objects.filter(event_id=event_id).first()
    if outbox is None:
        return 'missing'

    if ProcessedEvent.objects.filter(
        event_id=outbox.event_id,
        consumer_name=consumer_name,
    ).exists():
        return 'duplicate'

    bind_run_context(id_correlation=outbox.id_correlation, run_id=str(outbox.event_id))
    try:
        try:
            envelope = validate_and_sanitize_event(
                event_type=outbox.event_type,
                aggregate_type=outbox.aggregate_type,
                aggregate_id=outbox.aggregate_id,
                id_correlation=outbox.id_correlation,
                payload=outbox.payload,
                occurred_at=outbox.occurred_at,
                event_id=outbox.event_id,
                schema_version=outbox.schema_version,
            )
        except EventValidationError as exc:
            _record_dead_letter(
                event_id=outbox.event_id,
                consumer_name=consumer_name,
                event_type=outbox.event_type,
                id_correlation=outbox.id_correlation,
                error_class=DeadLetterEvent.ERROR_PERMANENT,
                error_code='INVALID_EVENT_SCHEMA',
                error_message=str(exc),
                retry_count=attempt,
                payload_snapshot=outbox.payload if isinstance(outbox.payload, dict) else {},
                exc=exc,
            )
            return 'dead_lettered'

        handler = get_consumers_for_event(outbox.event_type).get(consumer_name)
        if handler is None:
            exc = PermanentEventError(
                f'No handler registered for consumer={consumer_name!r} on {outbox.event_type!r}'
            )
            _record_dead_letter(
                event_id=outbox.event_id,
                consumer_name=consumer_name,
                event_type=outbox.event_type,
                id_correlation=outbox.id_correlation,
                error_class=DeadLetterEvent.ERROR_PERMANENT,
                error_code='UNKNOWN_CONSUMER',
                error_message=str(exc),
                retry_count=attempt,
                payload_snapshot=envelope.payload,
                exc=exc,
            )
            return 'dead_lettered'

        try:
            with transaction.atomic():
                _, created = ProcessedEvent.objects.get_or_create(
                    event_id=outbox.event_id,
                    consumer_name=consumer_name,
                )
                if not created:
                    return 'duplicate'
                handler(envelope)
            return 'processed'
        except Exception as exc:
            is_transient = isinstance(
                exc,
                (TransientEventError, OSError, TimeoutError, ConnectionError),
            )
            if is_transient and attempt < max_retries:
                countdown = compute_retry_delay_seconds(attempt)
                _logger.warning(
                    'outbox.consumer.retrying',
                    id_correlation=outbox.id_correlation,
                    event_id=str(outbox.event_id),
                    consumer_name=consumer_name,
                    event_type=outbox.event_type,
                    num_attempt=attempt + 1,
                    num_max_attempts=max_retries,
                    countdown_seconds=round(countdown, 3),
                )
                if retry_callback is not None:
                    retry_callback(countdown, exc)
                    return 'retrying'
                if eager:
                    return consume_outbox_event(
                        event_id=outbox.event_id,
                        consumer_name=consumer_name,
                        attempt=attempt + 1,
                        max_retries=max_retries,
                        eager=True,
                    )
                return 'retrying'

            error_class = (
                DeadLetterEvent.ERROR_TRANSIENT
                if is_transient
                else DeadLetterEvent.ERROR_PERMANENT
            )
            error_code = 'TRANSIENT_RETRIES_EXHAUSTED' if is_transient else 'PERMANENT_CONSUMER_ERROR'
            _record_dead_letter(
                event_id=outbox.event_id,
                consumer_name=consumer_name,
                event_type=outbox.event_type,
                id_correlation=outbox.id_correlation,
                error_class=error_class,
                error_code=error_code,
                error_message=str(exc) or exc.__class__.__name__,
                retry_count=attempt,
                payload_snapshot=envelope.payload,
                exc=exc,
            )
            return 'dead_lettered'
    finally:
        clear_run_context()


def prune_dispatched_outbox_events(*, days: int = DEFAULT_PRUNE_DAYS) -> int:
    """Delete dispatched OutboxEvent rows older than the retention window."""
    cutoff = timezone.now() - timedelta(days=days)
    deleted_count, _ = OutboxEvent.objects.filter(
        status=OutboxEvent.STATUS_DISPATCHED,
        dispatched_at__lt=cutoff,
    ).delete()
    return deleted_count
