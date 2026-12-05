"""CQRS Commands for Thread lifecycle (create, rename/pin update, transactional delete)."""

from __future__ import annotations

import uuid
from datetime import timedelta
from typing import Any

from django.db import transaction
from django.db.models import F, Q
from django.utils import timezone

from agents import storage as media_storage
from agents.events.bus import EventBus, get_event_bus
from agents.models import (
    Attachment,
    HubUser,
    RagDocument,
    Thread,
    ThreadSummary,
    purge_langgraph_checkpoints,
)
from agents.queries.thread_summary import (
    delete_thread_summary,
    merge_thread_summaries,
    sync_thread_summary_header,
)

VALID_AGENT_IDS = {choice[0] for choice in Thread.AGENT_CHOICES}
_UNSET: Any = object()


class ThreadCommandError(ValueError):
    """Base domain validation error raised by Thread CQRS commands."""


class InvalidAgentError(ThreadCommandError):
    """Raised when an unsupported agent_id is supplied."""


class ThreadNotFoundError(ThreadCommandError):
    """Raised when the target Thread does not exist or is not owned by the caller."""


class ImmutableAgentBindingError(ThreadCommandError):
    """Raised when attempting to change a Thread's bound Specialized Agent."""


class InvalidTitleError(ThreadCommandError):
    """Raised when a Thread rename payload provides an empty title."""


class CreateThreadCommand:
    """Create a Thread, sync ThreadSummary headers, and emit agents.thread.created."""

    def execute(
        self,
        *,
        owner: HubUser,
        agent_id: str = Thread.AGENT_GENERAL,
        title: str | None = None,
        id_correlation: str,
        event_bus: EventBus | None = None,
    ) -> Thread:
        if agent_id not in VALID_AGENT_IDS:
            raise InvalidAgentError(f'Unsupported agent_id: {agent_id}')

        cleaned_title = str(title).strip() if title is not None and str(title).strip() else 'New chat'
        is_title_custom = bool(
            title is not None and str(title).strip() and cleaned_title != 'New chat'
        )
        bus = event_bus or get_event_bus()

        with transaction.atomic():
            thread = Thread.objects.create(
                owner=owner,
                agent_id=agent_id,
                title=cleaned_title[:255],
                is_title_custom=is_title_custom,
                aggregate_version=1,
            )
            sync_thread_summary_header(thread)
            bus.publish(
                'agents.thread.created',
                aggregate_type='thread',
                aggregate_id=str(thread.thread_id),
                id_correlation=id_correlation,
                payload={
                    'thread_id': str(thread.thread_id),
                    'owner_id': str(thread.owner_id),
                    'agent_id': thread.agent_id,
                    'title': thread.title,
                    'is_pinned': thread.is_pinned,
                    'is_title_custom': thread.is_title_custom,
                    'last_model_profile_id': thread.last_model_profile_id,
                    'aggregate_version': thread.aggregate_version,
                },
            )
        return thread


class UpdateThreadCommand:
    """Update Thread header fields (rename/pin), increment version, and emit agents.thread.updated."""

    def execute(
        self,
        *,
        owner: HubUser,
        thread_id: uuid.UUID | str,
        title: Any = _UNSET,
        is_pinned: Any = _UNSET,
        agent_id: Any = _UNSET,
        id_correlation: str,
        event_bus: EventBus | None = None,
    ) -> Thread:
        bus = event_bus or get_event_bus()
        with transaction.atomic():
            thread = (
                Thread.objects.select_for_update()
                .filter(thread_id=thread_id, owner=owner)
                .select_related('owner')
                .first()
            )
            if thread is None:
                raise ThreadNotFoundError('Thread not found.')

            if agent_id is not _UNSET and agent_id != thread.agent_id:
                raise ImmutableAgentBindingError(
                    'A Thread cannot change its Specialized Agent after creation.'
                )

            update_fields = ['updated_at', 'aggregate_version']
            event_payload: dict[str, Any] = {
                'thread_id': str(thread.thread_id),
                'owner_id': str(thread.owner_id),
            }

            if title is not _UNSET:
                new_title = str(title).strip()
                if not new_title:
                    raise InvalidTitleError('Thread title cannot be empty.')
                thread.title = new_title[:255]
                thread.is_title_custom = True
                update_fields.extend(['title', 'is_title_custom'])
                event_payload['title'] = thread.title
                event_payload['is_title_custom'] = True

            if is_pinned is not _UNSET:
                thread.is_pinned = bool(is_pinned)
                update_fields.append('is_pinned')
                event_payload['is_pinned'] = thread.is_pinned

            thread.aggregate_version = (thread.aggregate_version or 1) + 1
            event_payload['aggregate_version'] = thread.aggregate_version

            thread.save(update_fields=update_fields)
            sync_thread_summary_header(thread)
            bus.publish(
                'agents.thread.updated',
                aggregate_type='thread',
                aggregate_id=str(thread.thread_id),
                id_correlation=id_correlation,
                payload=event_payload,
            )
        return thread


class DeleteThreadCommand:
    """Delete Thread, checkpoints, and ThreadSummary atomically, emitting agents.thread.deleted."""

    def execute(
        self,
        *,
        owner: HubUser,
        thread_id: uuid.UUID | str,
        id_correlation: str,
        event_bus: EventBus | None = None,
    ) -> list[str]:
        bus = event_bus or get_event_bus()
        with transaction.atomic():
            thread = (
                Thread.objects.select_for_update()
                .filter(thread_id=thread_id, owner=owner)
                .first()
            )
            if thread is None:
                raise ThreadNotFoundError('Thread not found.')

            tid = str(thread.thread_id)
            owner_id = str(thread.owner_id)
            next_version = (thread.aggregate_version or 1) + 1

            attachments = list(Attachment.objects.filter(thread=thread))
            rag_documents = list(RagDocument.objects.filter(thread=thread))
            turns = list(thread.turns.all())
            s3_targets = media_storage.collect_s3_targets(
                attachments=attachments,
                rag_documents=rag_documents,
                turns=turns,
            )

            Attachment.objects.filter(thread=thread).delete()
            RagDocument.objects.filter(thread=thread).delete()
            thread.delete()
            delete_thread_summary(tid)
            purge_langgraph_checkpoints([tid])

            bus.publish(
                'agents.thread.deleted',
                aggregate_type='thread',
                aggregate_id=tid,
                id_correlation=id_correlation,
                payload={
                    'thread_id': tid,
                    'owner_id': owner_id,
                    's3_targets': s3_targets,
                    'aggregate_version': next_version,
                },
            )
        return s3_targets


class MergeGuestThreadsCommand:
    """Reassign Guest Sandbox Threads and ThreadSummaries to an OAuth owner and emit agents.threads.merged."""

    def execute(
        self,
        *,
        source_owner: HubUser,
        target_owner: HubUser,
        id_correlation: str,
        event_bus: EventBus | None = None,
    ) -> list[str]:
        if source_owner.id == target_owner.id:
            return []

        bus = event_bus or get_event_bus()
        with transaction.atomic():
            guest_threads = list(Thread.objects.select_for_update().filter(owner=source_owner))
            merged_thread_ids = [str(thread.thread_id) for thread in guest_threads]
            next_version = max(((thread.aggregate_version or 1) for thread in guest_threads), default=0) + 1

            if merged_thread_ids:
                Thread.objects.filter(owner=source_owner).update(
                    owner=target_owner,
                    aggregate_version=F('aggregate_version') + 1,
                )

            merge_thread_summaries(source_owner=source_owner, target_owner=target_owner)
            source_owner_id = str(source_owner.id)
            source_owner.delete()

            bus.publish(
                'agents.threads.merged',
                aggregate_type='hub_user',
                aggregate_id=str(target_owner.id),
                id_correlation=id_correlation,
                payload={
                    'source_owner_id': source_owner_id,
                    'target_owner_id': str(target_owner.id),
                    'merged_thread_ids': merged_thread_ids,
                    'aggregate_version': next_version,
                },
            )
        return merged_thread_ids


class CleanupExpiredGuestSandboxesCommand:
    """Purge expired Guest Sandboxes, checkpoints, and ThreadSummaries, emitting agents.guest_sandbox.expired."""

    def execute(
        self,
        *,
        ttl_days: int = 14,
        dry_run: bool = False,
        id_correlation: str = '',
        event_bus: EventBus | None = None,
    ) -> dict[str, Any]:
        cutoff = timezone.now() - timedelta(days=max(1, int(ttl_days)))

        if dry_run:
            expired_user_ids = list(
                HubUser.objects.filter(
                    owner_type=HubUser.OWNER_PUBLIC,
                    last_active_at__lt=cutoff,
                ).values_list('id', flat=True)
            )
            expired_thread_ids = (
                [
                    str(tid)
                    for tid in Thread.objects.filter(owner_id__in=expired_user_ids).values_list(
                        'thread_id', flat=True
                    )
                ]
                if expired_user_ids
                else []
            )
            return {
                'deleted_users': len(expired_user_ids),
                'deleted_threads': len(expired_thread_ids),
                's3_targets': [],
                'cascade_rows': 0,
                'dry_run': True,
            }

        bus = event_bus or get_event_bus()
        with transaction.atomic():
            expired_users = list(
                HubUser.objects.select_for_update().filter(
                    owner_type=HubUser.OWNER_PUBLIC,
                    last_active_at__lt=cutoff,
                )
            )
            if not expired_users:
                return {
                    'deleted_users': 0,
                    'deleted_threads': 0,
                    's3_targets': [],
                    'cascade_rows': 0,
                    'dry_run': False,
                }

            user_ids = [user.id for user in expired_users]
            threads = list(Thread.objects.filter(owner_id__in=user_ids).prefetch_related('turns'))
            thread_ids = [str(thread.thread_id) for thread in threads]

            s3_targets = media_storage.collect_s3_targets(
                attachments=Attachment.objects.filter(owner_id__in=user_ids),
                rag_documents=RagDocument.objects.filter(owner_id__in=user_ids),
                turns=[turn for thread in threads for turn in thread.turns.all()],
            )

            if thread_ids:
                purge_langgraph_checkpoints(thread_ids)

            summary_filter = Q(owner_id__in=user_ids)
            if thread_ids:
                summary_filter |= Q(thread_id__in=thread_ids)
            ThreadSummary.objects.filter(summary_filter).delete()

            cascade_rows, _ = HubUser.objects.filter(id__in=user_ids).delete()

            aggregate_id = (
                str(user_ids[0]) if len(user_ids) == 1 else f'batch:{uuid.uuid4().hex[:12]}'
            )
            corr_id = id_correlation or f'cor_{uuid.uuid4().hex[:12]}'
            bus.publish(
                'agents.guest_sandbox.expired',
                aggregate_type='guest_sandbox',
                aggregate_id=aggregate_id,
                id_correlation=corr_id,
                payload={
                    'expired_owner_ids': [str(uid) for uid in user_ids],
                    'deleted_thread_ids': thread_ids,
                    's3_targets': s3_targets,
                },
            )

        return {
            'deleted_users': len(user_ids),
            'deleted_threads': len(thread_ids),
            's3_targets': s3_targets,
            'cascade_rows': cascade_rows,
            'dry_run': False,
        }