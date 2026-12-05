"""CQRS / Transactional Outbox event registry and EventBus exports."""

from agents.events.bus import (
    EventBus,
    PermanentEventError,
    TransientEventError,
    claim_outbox_events,
    compute_retry_delay_seconds,
    consume_outbox_event,
    dispatch_outbox_events,
    get_consumers_for_event,
    get_event_bus,
    is_eager_event_bus,
    prune_dispatched_outbox_events,
    register_consumer,
    temporary_consumer,
    use_eager_event_bus,
)
from agents.events.registry import (
    EVENT_REGISTRY_V1,
    SCHEMA_VERSION_V1,
    DomainEventEnvelope,
    EventValidationError,
    validate_and_sanitize_event,
)

__all__ = [
    'DomainEventEnvelope',
    'EVENT_REGISTRY_V1',
    'EventBus',
    'EventValidationError',
    'PermanentEventError',
    'SCHEMA_VERSION_V1',
    'TransientEventError',
    'claim_outbox_events',
    'compute_retry_delay_seconds',
    'consume_outbox_event',
    'dispatch_outbox_events',
    'get_consumers_for_event',
    'get_event_bus',
    'is_eager_event_bus',
    'prune_dispatched_outbox_events',
    'register_consumer',
    'temporary_consumer',
    'use_eager_event_bus',
    'validate_and_sanitize_event',
]
