"""ThreadSummary read-model helpers, rebuild logic, and CQRS query functions."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from django.contrib.postgres.search import SearchQuery, SearchVector
from django.db import transaction
from django.db.models import F, Q

from agents.models import HubUser, Thread, ThreadSummary, Turn

PREVIEW_MAX_LENGTH = 200
SEARCH_VECTOR_CONFIG = 'english'


def build_message_preview(content: str, *, max_length: int = PREVIEW_MAX_LENGTH) -> str:
    """Normalize whitespace and truncate a message into a concise sidebar preview."""
    normalized = ' '.join((content or '').split())
    if len(normalized) <= max_length:
        return normalized
    return normalized[: max_length - 3].rstrip() + '...'


def build_search_text(turn_contents: Sequence[str]) -> str:
    """Build combined searchable text from Turn contents (titles are indexed separately via title)."""
    parts: list[str] = []
    for content in turn_contents:
        cleaned = ' '.join((content or '').split())
        if cleaned:
            parts.append(cleaned)
    return ' '.join(parts)


def build_search_vector() -> Any:
    """Build weighted SearchVector combining title (weight A) and search_text (weight B)."""
    return (
        SearchVector('title', weight='A', config=SEARCH_VECTOR_CONFIG)
        + SearchVector('search_text', weight='B', config=SEARCH_VECTOR_CONFIG)
    )


def rebuild_thread_summaries(
    *,
    summary_model: type[Any] = ThreadSummary,
    thread_model: type[Any] = Thread,
    turn_model: type[Any] = Turn,
) -> dict[str, int]:
    """Idempotently backfill and rebuild all ThreadSummary rows from Thread and Turn."""
    with transaction.atomic():
        valid_thread_ids = list(thread_model.objects.values_list('thread_id', flat=True))
        deleted_count, _ = summary_model.objects.exclude(thread_id__in=valid_thread_ids).delete()

        threads = list(thread_model.objects.order_by('created_at'))
        turns_by_thread: dict[Any, list[Any]] = {}
        for turn in turn_model.objects.order_by('created_at', 'id').only('thread_id', 'content'):
            turns_by_thread.setdefault(turn.thread_id, []).append(turn.content or '')

        rebuilt_count = 0
        for thread in threads:
            contents = turns_by_thread.get(thread.thread_id, [])
            last_preview = build_message_preview(contents[-1]) if contents else ''
            search_text = build_search_text(contents)
            agg_version = getattr(thread, 'aggregate_version', 1) or 1

            summary_model.objects.update_or_create(
                thread_id=thread.thread_id,
                defaults={
                    'owner_id': thread.owner_id,
                    'agent_id': thread.agent_id,
                    'title': thread.title,
                    'is_title_custom': thread.is_title_custom,
                    'is_pinned': thread.is_pinned,
                    'turn_count': len(contents),
                    'last_message_preview': last_preview,
                    'search_text': search_text,
                    'last_aggregate_version': agg_version,
                    'last_occurred_at': thread.updated_at,
                    'created_at': thread.created_at,
                    'updated_at': thread.updated_at,
                },
            )
            rebuilt_count += 1

        if rebuilt_count:
            summary_model.objects.update(search_vector=build_search_vector())

    return {'rebuilt': rebuilt_count, 'deleted': deleted_count}


def query_thread_summaries(
    *,
    owner: HubUser,
    agent_id: str = '',
    query: str = '',
):
    """Query ThreadSummary with hybrid SearchVectorField + icontains partial-word fallback."""
    queryset = ThreadSummary.objects.filter(owner=owner).select_related('owner')

    if agent_id:
        queryset = queryset.filter(agent_id=agent_id)

    cleaned_query = (query or '').strip()
    if cleaned_query:
        fts_query = SearchQuery(cleaned_query, config=SEARCH_VECTOR_CONFIG)
        queryset = queryset.filter(
            Q(search_vector=fts_query)
            | Q(title__icontains=cleaned_query)
            | Q(search_text__icontains=cleaned_query)
        )

    return queryset.order_by('-is_pinned', '-updated_at')


def sync_thread_summary_header(thread: Thread) -> ThreadSummary:
    """Synchronously upsert ThreadSummary header fields inside the write transaction."""
    existing = ThreadSummary.objects.filter(thread_id=thread.thread_id).first()
    if existing is None:
        summary = ThreadSummary.objects.create(
            thread_id=thread.thread_id,
            owner_id=thread.owner_id,
            agent_id=thread.agent_id,
            title=thread.title,
            is_title_custom=thread.is_title_custom,
            is_pinned=thread.is_pinned,
            search_text='',
            last_aggregate_version=getattr(thread, 'aggregate_version', 1) or 1,
            created_at=thread.created_at,
            updated_at=thread.updated_at,
        )
    else:
        update_fields = [
            'owner_id',
            'agent_id',
            'title',
            'is_title_custom',
            'is_pinned',
            'last_aggregate_version',
            'updated_at',
        ]
        existing.owner_id = thread.owner_id
        existing.agent_id = thread.agent_id
        existing.title = thread.title
        existing.is_title_custom = thread.is_title_custom
        existing.is_pinned = thread.is_pinned
        existing.last_aggregate_version = max(
            existing.last_aggregate_version or 1,
            getattr(thread, 'aggregate_version', 1) or 1,
        )
        existing.updated_at = thread.updated_at
        existing.save(update_fields=update_fields)
        summary = existing

    ThreadSummary.objects.filter(thread_id=thread.thread_id).update(
        search_vector=build_search_vector()
    )
    return summary


def delete_thread_summary(thread_id) -> int:
    """Delete a ThreadSummary row synchronously when a Thread is deleted."""
    deleted, _ = ThreadSummary.objects.filter(thread_id=thread_id).delete()
    return deleted


def delete_thread_summaries_for_threads(
    *,
    owner_ids: Sequence[Any] = (),
    thread_ids: Sequence[Any] = (),
) -> int:
    """Delete ThreadSummary rows matching any of the given owner_ids or thread_ids."""
    summary_filter = Q()
    if owner_ids:
        summary_filter |= Q(owner_id__in=list(owner_ids))
    if thread_ids:
        summary_filter |= Q(thread_id__in=list(thread_ids))
    if not summary_filter:
        return 0
    deleted, _ = ThreadSummary.objects.filter(summary_filter).delete()
    return deleted


def fetch_turns_for_threads(thread_ids: Sequence[Any]) -> dict[Any, list[Turn]]:
    """Fetch ordered Turn objects grouped by thread_id for a batch of ThreadSummary rows."""
    turns_by_thread: dict[Any, list[Turn]] = {}
    if not thread_ids:
        return turns_by_thread
    for turn in Turn.objects.filter(thread_id__in=list(thread_ids)).order_by('created_at', 'id'):
        turns_by_thread.setdefault(turn.thread_id, []).append(turn)
    return turns_by_thread


def merge_thread_summaries(*, source_owner: HubUser, target_owner: HubUser) -> int:
    """Reassign ThreadSummary ownership synchronously during guest-to-OAuth merge."""
    return ThreadSummary.objects.filter(owner=source_owner).update(
        owner=target_owner,
        last_aggregate_version=F('last_aggregate_version') + 1,
    )

