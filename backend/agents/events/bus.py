"""PostgreSQL Transactional Outbox EventBus, lease-locked sweeper, and consumer runner."""

from __future__ import annotations

import random
import time
import uuid
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from datetime import timedelta
from enum import StrEnum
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


class ConsumeStatus(StrEnum):
    """Outcome of executing an isolated outbox consumer."""

    MISSING = 'missing'
    DUPLICATE = 'duplicate'
    DEAD_LETTERED = 'dead_lettered'
    RETRYING = 'retrying'
    PROCESSED = 'processed'


@dataclass(frozen=True, slots=True)
class _DeadLetterContext:
    consumer_name: str
    error_class: str
    error_code: str
    exc: Exception
    attempt: int = 0
    max_attempts: int = MAX_CONSUMER_RETRIES + 1
    duration_ms: int = 0
    payload_snapshot: dict[str, Any] | None = None


def envelope_from_outbox(row: OutboxEvent) -> DomainEventEnvelope:
    """Reconstruct and validate a DomainEventEnvelope from an OutboxEvent row."""
    return validate_and_sanitize_event(
        event_type=row.event_type,
        aggregate_type=row.aggregate_type,
        aggregate_id=row.aggregate_id,
        id_correlation=row.id_correlation,
        payload=row.payload,
        occurred_at=row.occurred_at,
        event_id=row.event_id,
        schema_version=row.schema_version,
    )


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
        aggregate_version: int | None = None,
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
        resolved_version = (
            aggregate_version
            if aggregate_version is not None
            else envelope.payload.get('aggregate_version')
        )

        outbox = OutboxEvent.objects.create(
            event_id=envelope.event_id,
            event_type=envelope.event_type,
            schema_version=envelope.schema_version,
            aggregate_type=envelope.aggregate_type,
            aggregate_id=envelope.aggregate_id,
            aggregate_version=resolved_version,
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
    outbox: OutboxEvent,
    context: _DeadLetterContext,
) -> DeadLetterEvent:
    raw_message = str(context.exc) or context.exc.__class__.__name__
    sanitized_message = str(sanitize_payload(raw_message))
    snapshot_input = (
        context.payload_snapshot
        if context.payload_snapshot is not None
        else (outbox.payload if isinstance(outbox.payload, dict) else {})
    )
    sanitized_snapshot = sanitize_payload(snapshot_input)
    dlq, _ = DeadLetterEvent.objects.update_or_create(
        event_id=outbox.event_id,
        consumer_name=context.consumer_name,
        defaults={
            'event_type': outbox.event_type,
            'id_correlation': outbox.id_correlation,
            'error_class': context.error_class,
            'error_code': context.error_code[:64],
            'error_message': sanitized_message,
            'retry_count': context.attempt,
            'payload_snapshot': sanitized_snapshot,
            'status': DeadLetterEvent.STATUS_OPEN,
            'replayed_at': None,
        },
    )
    _logger.error(
        'outbox.consumer.dead_lettered',
        id_correlation=outbox.id_correlation,
        str_event_id=str(outbox.event_id),
        str_consumer_name=context.consumer_name,
        str_event_type=outbox.event_type,
        str_error_class=context.error_class,
        str_error_code=context.error_code,
        str_error_message=sanitized_message,
        num_attempt=context.attempt + 1,
        num_max_attempts=context.max_attempts,
        num_duration_ms=context.duration_ms,
    )
    with sentry_sdk.new_scope() as scope:
        scope.set_tag('id_correlation', outbox.id_correlation)
        sentry_sdk.capture_exception(context.exc)
    return dlq


def _mark_outbox_dispatched(event_id: uuid.UUID) -> None:
    OutboxEvent.objects.filter(event_id=event_id).update(
        status=OutboxEvent.STATUS_DISPATCHED,
        dispatched_at=timezone.now(),
        locked_at=None,
    )


def _mark_dlq_replayed_if_open(event_id: uuid.UUID, consumer_name: str) -> None:
    DeadLetterEvent.objects.filter(
        event_id=event_id,
        consumer_name=consumer_name,
        status=DeadLetterEvent.STATUS_OPEN,
    ).update(
        status=DeadLetterEvent.STATUS_REPLAYED,
        replayed_at=timezone.now(),
    )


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
            envelope_from_outbox(row)
        except EventValidationError as exc:
            _record_dead_letter(
                outbox=row,
                context=_DeadLetterContext(
                    consumer_name='__dispatcher__',
                    error_class=DeadLetterEvent.ERROR_PERMANENT,
                    error_code='INVALID_OUTBOX_EVENT',
                    exc=exc,
                    attempt=0,
                    max_attempts=1,
                    duration_ms=0,
                ),
            )
            _mark_outbox_dispatched(row.event_id)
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

        _mark_outbox_dispatched(row.event_id)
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
) -> ConsumeStatus:
    """Execute one isolated consumer with ProcessedEvent idempotency, retries, and DLQ fallback."""
    outbox = OutboxEvent.objects.filter(event_id=event_id).first()
    if outbox is None:
        return ConsumeStatus.MISSING

    if ProcessedEvent.objects.filter(
        event_id=outbox.event_id,
        consumer_name=consumer_name,
    ).exists():
        _mark_dlq_replayed_if_open(outbox.event_id, consumer_name)
        return ConsumeStatus.DUPLICATE

    started_at = time.monotonic()
    max_attempts = max_retries + 1
    bind_run_context(id_correlation=outbox.id_correlation, run_id=str(outbox.event_id))
    try:
        try:
            envelope = envelope_from_outbox(outbox)
        except EventValidationError as exc:
            duration_ms = int((time.monotonic() - started_at) * 1000)
            _record_dead_letter(
                outbox=outbox,
                context=_DeadLetterContext(
                    consumer_name=consumer_name,
                    error_class=DeadLetterEvent.ERROR_PERMANENT,
                    error_code='INVALID_EVENT_SCHEMA',
                    exc=exc,
                    attempt=attempt,
                    max_attempts=1,
                    duration_ms=duration_ms,
                ),
            )
            return ConsumeStatus.DEAD_LETTERED

        handler = get_consumers_for_event(outbox.event_type).get(consumer_name)
        if handler is None:
            exc = PermanentEventError(
                f'No handler registered for consumer={consumer_name!r} on {outbox.event_type!r}'
            )
            duration_ms = int((time.monotonic() - started_at) * 1000)
            _record_dead_letter(
                outbox=outbox,
                context=_DeadLetterContext(
                    consumer_name=consumer_name,
                    error_class=DeadLetterEvent.ERROR_PERMANENT,
                    error_code='UNKNOWN_CONSUMER',
                    exc=exc,
                    attempt=attempt,
                    max_attempts=1,
                    duration_ms=duration_ms,
                    payload_snapshot=envelope.payload,
                ),
            )
            return ConsumeStatus.DEAD_LETTERED

        try:
            with transaction.atomic():
                _, created = ProcessedEvent.objects.get_or_create(
                    event_id=outbox.event_id,
                    consumer_name=consumer_name,
                )
                if not created:
                    _mark_dlq_replayed_if_open(outbox.event_id, consumer_name)
                    return ConsumeStatus.DUPLICATE
                handler(envelope)
                _mark_dlq_replayed_if_open(outbox.event_id, consumer_name)
            return ConsumeStatus.PROCESSED
        except Exception as exc:
            duration_ms = int((time.monotonic() - started_at) * 1000)
            is_transient = isinstance(
                exc,
                (TransientEventError, OSError, TimeoutError, ConnectionError),
            )
            if is_transient and attempt < max_retries:
                countdown = compute_retry_delay_seconds(attempt)
                _logger.warning(
                    'outbox.consumer.retrying',
                    id_correlation=outbox.id_correlation,
                    str_event_id=str(outbox.event_id),
                    str_consumer_name=consumer_name,
                    str_event_type=outbox.event_type,
                    num_attempt=attempt + 1,
                    num_max_attempts=max_attempts,
                    num_countdown_seconds=round(countdown, 3),
                )
                if retry_callback is not None:
                    retry_callback(countdown, exc)
                    return ConsumeStatus.RETRYING
                if eager:
                    return consume_outbox_event(
                        event_id=outbox.event_id,
                        consumer_name=consumer_name,
                        attempt=attempt + 1,
                        max_retries=max_retries,
                        eager=True,
                    )
                return ConsumeStatus.RETRYING

            error_class = (
                DeadLetterEvent.ERROR_TRANSIENT
                if is_transient
                else DeadLetterEvent.ERROR_PERMANENT
            )
            error_code = 'TRANSIENT_RETRIES_EXHAUSTED' if is_transient else 'PERMANENT_CONSUMER_ERROR'
            _record_dead_letter(
                outbox=outbox,
                context=_DeadLetterContext(
                    consumer_name=consumer_name,
                    error_class=error_class,
                    error_code=error_code,
                    exc=exc,
                    attempt=attempt,
                    max_attempts=max_attempts if is_transient else 1,
                    duration_ms=duration_ms,
                    payload_snapshot=envelope.payload,
                ),
            )
            return ConsumeStatus.DEAD_LETTERED
    finally:
        clear_run_context()


def prune_dispatched_outbox_events(*, days: int = DEFAULT_PRUNE_DAYS) -> int:
    """Delete dispatched OutboxEvent rows older than the retention window, preserving open DLQ rows."""
    cutoff = timezone.now() - timedelta(days=days)
    open_dlq_event_ids = DeadLetterEvent.objects.filter(
        status=DeadLetterEvent.STATUS_OPEN,
    ).values_list('event_id', flat=True)
    deleted_count, _ = (
        OutboxEvent.objects.filter(
            status=OutboxEvent.STATUS_DISPATCHED,
            dispatched_at__lt=cutoff,
        )
        .exclude(event_id__in=open_dlq_event_ids)
        .delete()
    )
    return deleted_count
