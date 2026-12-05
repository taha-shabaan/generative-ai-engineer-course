"""Idempotent, version-ordered EventBus consumers maintaining ThreadSummary read models."""

from __future__ import annotations

from datetime import datetime

from django.contrib.postgres.search import SearchVector
from django.db.models import Q

from agents.events.bus import register_consumer
from agents.events.registry import DomainEventEnvelope
from agents.models import Thread, ThreadSummary
from agents.queries.thread_summary import (
    SEARCH_VECTOR_CONFIG,
    build_message_preview,
    build_search_text,
)

THREAD_SUMMARY_CONSUMER = 'thread_summary'


def _is_stale_update(
    summary: ThreadSummary,
    *,
    aggregate_version: int,
    occurred_at: datetime,
) -> bool:
    if aggregate_version < summary.last_aggregate_version:
        return True
    if (
        aggregate_version == summary.last_aggregate_version
        and summary.last_occurred_at is not None
        and occurred_at < summary.last_occurred_at
    ):
        return True
    return False


def _refresh_search_vector(thread_id) -> None:
    ThreadSummary.objects.filter(thread_id=thread_id).update(
        search_vector=SearchVector('title', 'search_text', config=SEARCH_VECTOR_CONFIG)
    )


def handle_thread_created(envelope: DomainEventEnvelope) -> None:
    payload = envelope.payload
    thread_id = payload['thread_id']
    agg_version = int(payload.get('aggregate_version', 1))

    existing = ThreadSummary.objects.filter(thread_id=thread_id).first()
    if existing is not None and _is_stale_update(
        existing,
        aggregate_version=agg_version,
        occurred_at=envelope.occurred_at,
    ):
        return

    title = payload.get('title') or 'New chat'
    search_text = build_search_text(title, [])
    ThreadSummary.objects.update_or_create(
        thread_id=thread_id,
        defaults={
            'owner_id': payload['owner_id'],
            'agent_id': payload.get('agent_id') or Thread.AGENT_GENERAL,
            'title': title,
            'is_title_custom': bool(payload.get('is_title_custom', False)),
            'is_pinned': bool(payload.get('is_pinned', False)),
            'search_text': search_text,
            'last_aggregate_version': agg_version,
            'last_occurred_at': envelope.occurred_at,
            'created_at': envelope.occurred_at,
            'updated_at': envelope.occurred_at,
        },
    )
    _refresh_search_vector(thread_id)


def handle_thread_updated(envelope: DomainEventEnvelope) -> None:
    payload = envelope.payload
    thread_id = payload['thread_id']
    agg_version = int(payload.get('aggregate_version', 1))

    summary = ThreadSummary.objects.filter(thread_id=thread_id).first()
    if summary is None:
        return
    if _is_stale_update(summary, aggregate_version=agg_version, occurred_at=envelope.occurred_at):
        return

    update_fields = ['last_aggregate_version', 'last_occurred_at', 'updated_at']
    if payload.get('title') is not None:
        summary.title = payload['title']
        summary.search_text = build_search_text(
            summary.title,
            [summary.search_text] if summary.search_text else [],
        )
        update_fields.extend(['title', 'search_text'])
    if payload.get('is_pinned') is not None:
        summary.is_pinned = bool(payload['is_pinned'])
        update_fields.append('is_pinned')
    if payload.get('is_title_custom') is not None:
        summary.is_title_custom = bool(payload['is_title_custom'])
        update_fields.append('is_title_custom')

    summary.last_aggregate_version = agg_version
    summary.last_occurred_at = envelope.occurred_at
    summary.updated_at = envelope.occurred_at
    summary.save(update_fields=update_fields)
    if 'title' in update_fields:
        _refresh_search_vector(thread_id)


def handle_thread_deleted(envelope: DomainEventEnvelope) -> None:
    payload = envelope.payload
    thread_id = payload['thread_id']
    agg_version = int(payload.get('aggregate_version', 1))

    summary = ThreadSummary.objects.filter(thread_id=thread_id).first()
    if summary is not None and _is_stale_update(
        summary,
        aggregate_version=agg_version,
        occurred_at=envelope.occurred_at,
    ):
        return
    ThreadSummary.objects.filter(thread_id=thread_id).delete()


def handle_threads_merged(envelope: DomainEventEnvelope) -> None:
    payload = envelope.payload
    source_owner_id = payload['source_owner_id']
    target_owner_id = payload['target_owner_id']
    merged_thread_ids = payload.get('merged_thread_ids') or []
    agg_version = int(payload.get('aggregate_version', 1))

    qs = ThreadSummary.objects.filter(owner_id=source_owner_id)
    if merged_thread_ids:
        qs = ThreadSummary.objects.filter(
            Q(thread_id__in=merged_thread_ids) | Q(owner_id=source_owner_id)
        )
    qs.filter(last_aggregate_version__lte=agg_version).update(
        owner_id=target_owner_id,
        last_aggregate_version=agg_version,
        last_occurred_at=envelope.occurred_at,
        updated_at=envelope.occurred_at,
    )


def handle_turn_completed(envelope: DomainEventEnvelope) -> None:
    payload = envelope.payload
    thread_id = payload['thread_id']
    agg_version = int(payload.get('aggregate_version', 1))

    summary = ThreadSummary.objects.filter(thread_id=thread_id).first()
    if summary is None:
        summary = ThreadSummary.objects.create(
            thread_id=thread_id,
            owner_id=payload['owner_id'],
            agent_id=payload.get('agent_id') or Thread.AGENT_GENERAL,
            title='New chat',
            last_aggregate_version=0,
            created_at=envelope.occurred_at,
            updated_at=envelope.occurred_at,
        )
    elif _is_stale_update(summary, aggregate_version=agg_version, occurred_at=envelope.occurred_at):
        return

    preview = build_message_preview(payload.get('content_preview', ''))
    explicit_turn_count = payload.get('turn_count')
    if explicit_turn_count is not None:
        summary.turn_count = int(explicit_turn_count)
    else:
        summary.turn_count = summary.turn_count + 1

    if preview:
        summary.last_message_preview = preview
        summary.search_text = build_search_text(
            summary.search_text or summary.title,
            [payload.get('content_preview', '')],
        )

    summary.last_aggregate_version = agg_version
    summary.last_occurred_at = envelope.occurred_at
    summary.updated_at = envelope.occurred_at
    summary.save(
        update_fields=[
            'turn_count',
            'last_message_preview',
            'search_text',
            'last_aggregate_version',
            'last_occurred_at',
            'updated_at',
        ]
    )
    _refresh_search_vector(thread_id)


def handle_guest_sandbox_expired(envelope: DomainEventEnvelope) -> None:
    payload = envelope.payload
    expired_owner_ids = payload.get('expired_owner_ids') or []
    deleted_thread_ids = payload.get('deleted_thread_ids') or []

    filters = Q()
    if deleted_thread_ids:
        filters |= Q(thread_id__in=deleted_thread_ids)
    if expired_owner_ids:
        filters |= Q(owner_id__in=expired_owner_ids)
    if filters:
        ThreadSummary.objects.filter(filters).delete()


def register_thread_summary_consumers() -> None:
    """Register all ThreadSummary projections on the EventBus."""
    register_consumer('agents.thread.created', THREAD_SUMMARY_CONSUMER, handle_thread_created)
    register_consumer('agents.thread.updated', THREAD_SUMMARY_CONSUMER, handle_thread_updated)
    register_consumer('agents.thread.deleted', THREAD_SUMMARY_CONSUMER, handle_thread_deleted)
    register_consumer('agents.threads.merged', THREAD_SUMMARY_CONSUMER, handle_threads_merged)
    register_consumer('agents.turn.completed', THREAD_SUMMARY_CONSUMER, handle_turn_completed)
    register_consumer(
        'agents.guest_sandbox.expired',
        THREAD_SUMMARY_CONSUMER,
        handle_guest_sandbox_expired,
    )
