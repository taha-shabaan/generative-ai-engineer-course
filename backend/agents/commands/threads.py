"""CQRS Commands for Thread lifecycle (create, rename/pin update, transactional delete)."""

from __future__ import annotations

import uuid
from typing import Any

from django.db import transaction

from agents import storage as media_storage
from agents.events.bus import EventBus, get_event_bus
from agents.models import (
    Attachment,
    HubUser,
    RagDocument,
    Thread,
    purge_langgraph_checkpoints,
)
from agents.queries.thread_summary import delete_thread_summary, sync_thread_summary_header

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