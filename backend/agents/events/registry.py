"""Strict Pydantic v1 Domain Event registry and payload sanitization."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from agents.observability import sanitize_payload

SCHEMA_VERSION_V1 = '1.0.0'


class EventValidationError(ValueError):
    """Raised when an event type is unregistered or its envelope/payload fails v1 schema validation."""


class _StrictPayloadModel(BaseModel):
    model_config = ConfigDict(extra='forbid')


class ThreadCreatedPayload(_StrictPayloadModel):
    thread_id: str = Field(min_length=1)
    owner_id: str = Field(min_length=1)
    agent_id: str = Field(min_length=1)
    title: str = 'New chat'
    is_pinned: bool = False
    is_title_custom: bool = False
    last_model_profile_id: str = ''
    aggregate_version: int = Field(default=1, ge=1)


class ThreadUpdatedPayload(_StrictPayloadModel):
    thread_id: str = Field(min_length=1)
    owner_id: str = Field(min_length=1)
    title: str | None = None
    is_pinned: bool | None = None
    is_title_custom: bool | None = None
    last_model_profile_id: str | None = None
    aggregate_version: int = Field(default=1, ge=1)


class ThreadDeletedPayload(_StrictPayloadModel):
    thread_id: str = Field(min_length=1)
    owner_id: str = Field(min_length=1)
    s3_targets: list[str] = Field(default_factory=list)
    aggregate_version: int = Field(default=1, ge=1)


class ThreadsMergedPayload(_StrictPayloadModel):
    source_owner_id: str = Field(min_length=1)
    target_owner_id: str = Field(min_length=1)
    merged_thread_ids: list[str] = Field(default_factory=list)
    aggregate_version: int = Field(default=1, ge=1)


class TurnCompletedPayload(_StrictPayloadModel):
    thread_id: str = Field(min_length=1)
    turn_id: str = Field(min_length=1)
    owner_id: str = Field(min_length=1)
    agent_id: str = Field(min_length=1)
    role: str = Field(min_length=1)
    content_preview: str = ''
    turn_contents: list[str] = Field(default_factory=list)
    turn_count: int | None = Field(default=None, ge=0)
    model_profile_id: str = ''
    aggregate_version: int = Field(default=1, ge=1)


class GuestSandboxExpiredPayload(_StrictPayloadModel):
    expired_owner_ids: list[str] = Field(default_factory=list)
    deleted_thread_ids: list[str] = Field(default_factory=list)
    s3_targets: list[str] = Field(default_factory=list)


EVENT_REGISTRY_V1: dict[str, type[_StrictPayloadModel]] = {
    'agents.thread.created': ThreadCreatedPayload,
    'agents.thread.updated': ThreadUpdatedPayload,
    'agents.thread.deleted': ThreadDeletedPayload,
    'agents.threads.merged': ThreadsMergedPayload,
    'agents.turn.completed': TurnCompletedPayload,
    'agents.guest_sandbox.expired': GuestSandboxExpiredPayload,
}


class DomainEventEnvelope(BaseModel):
    """Canonical Domain Event envelope persisted to OutboxEvent and delivered to consumers."""

    model_config = ConfigDict(extra='forbid')

    event_id: uuid.UUID = Field(default_factory=uuid.uuid4)
    event_type: str = Field(min_length=1)
    schema_version: Literal['1.0.0'] = SCHEMA_VERSION_V1
    aggregate_type: str = Field(min_length=1)
    aggregate_id: str = Field(min_length=1)
    id_correlation: str = Field(min_length=1)
    occurred_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    payload: dict[str, Any]

    @field_validator('occurred_at')
    @classmethod
    def _ensure_utc(cls, value: datetime) -> datetime:
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)


def validate_and_sanitize_event(
    *,
    event_type: str,
    aggregate_type: str,
    aggregate_id: str,
    id_correlation: str,
    payload: dict[str, Any],
    occurred_at: datetime | None = None,
    event_id: uuid.UUID | str | None = None,
    schema_version: str = SCHEMA_VERSION_V1,
) -> DomainEventEnvelope:
    """Validate event_type and payload against strict v1 schemas and scrub sensitive data."""
    payload_model = EVENT_REGISTRY_V1.get(event_type)
    if payload_model is None:
        raise EventValidationError(f'Unregistered domain event type: {event_type!r}')

    if not isinstance(payload, dict):
        raise EventValidationError(f'Event payload for {event_type!r} must be a dict')

    try:
        validated_payload = payload_model.model_validate(payload)
        sanitized_payload = sanitize_payload(validated_payload.model_dump(mode='json'))
        envelope_kwargs: dict[str, Any] = {
            'event_type': event_type,
            'schema_version': schema_version,
            'aggregate_type': aggregate_type,
            'aggregate_id': str(aggregate_id),
            'id_correlation': id_correlation,
            'payload': sanitized_payload,
        }
        if event_id is not None:
            envelope_kwargs['event_id'] = event_id
        if occurred_at is not None:
            envelope_kwargs['occurred_at'] = occurred_at
        return DomainEventEnvelope.model_validate(envelope_kwargs)
    except ValidationError as exc:
        raise EventValidationError(f'Invalid domain event {event_type!r}: {exc}') from exc
