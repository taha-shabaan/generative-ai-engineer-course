"""Idempotent async S3 cleanup consumer subscribed to Thread deletion events."""

from __future__ import annotations

from agents import storage as media_storage
from agents.events.bus import (
    PermanentEventError,
    TransientEventError,
    register_consumer,
)
from agents.events.registry import DomainEventEnvelope

S3_CLEANUP_CONSUMER = 's3_cleanup'

_TRANSIENT_S3_ERROR_CODES = frozenset({
    'SlowDown',
    'RequestTimeout',
    'RequestTimeoutException',
    'ServiceUnavailable',
    'InternalError',
    'Throttling',
    'ThrottlingException',
})


def _classify_s3_exception(exc: Exception) -> Exception:
    if isinstance(exc, (PermanentEventError, TransientEventError, OSError, TimeoutError, ConnectionError)):
        return exc

    try:
        from botocore.exceptions import BotoCoreError, ClientError
    except ImportError:
        return exc

    if isinstance(exc, ClientError):
        response = getattr(exc, 'response', {}) or {}
        status_code = (response.get('ResponseMetadata') or {}).get('HTTPStatusCode')
        error_code = (response.get('Error') or {}).get('Code', '')
        if status_code in (429, 500, 502, 503, 504) or error_code in _TRANSIENT_S3_ERROR_CODES:
            return TransientEventError(str(exc))
        return PermanentEventError(str(exc))

    if isinstance(exc, BotoCoreError):
        return TransientEventError(str(exc))

    return exc


def handle_s3_cleanup(envelope: DomainEventEnvelope) -> None:
    """Delete captured S3 objects for a deleted Thread or expired Guest Sandbox via MediaStorageAdapter."""
    raw_targets = envelope.payload.get('s3_targets') or []
    s3_targets = [str(target).strip() for target in raw_targets if str(target).strip()]
    if not s3_targets:
        return

    try:
        media_storage.get_media_storage().delete_objects(s3_targets)
    except Exception as exc:
        classified = _classify_s3_exception(exc)
        if classified is exc:
            raise
        raise classified from exc


handle_thread_deleted_s3_cleanup = handle_s3_cleanup


def register_s3_cleanup_consumers() -> None:
    """Register S3 cleanup consumer on the process EventBus."""
    register_consumer(
        'agents.thread.deleted',
        S3_CLEANUP_CONSUMER,
        handle_s3_cleanup,
    )
    register_consumer(
        'agents.guest_sandbox.expired',
        S3_CLEANUP_CONSUMER,
        handle_s3_cleanup,
    )