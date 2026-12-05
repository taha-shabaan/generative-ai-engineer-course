"""Tests for Thread CQRS lifecycle commands, synchronous ThreadSummary sync, and async S3 cleanup."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

from django.test import TestCase
from rest_framework.test import APITestCase

from agents.commands import (
    CreateThreadCommand,
    DeleteThreadCommand,
    ImmutableAgentBindingError,
    InvalidAgentError,
    InvalidTitleError,
    ThreadNotFoundError,
    UpdateThreadCommand,
)
from agents.events.bus import (
    ConsumeStatus,
    EventBus,
    PermanentEventError,
    TransientEventError,
    consume_outbox_event,
    use_eager_event_bus,
)
from agents.models import (
    Attachment,
    DeadLetterEvent,
    HubUser,
    OutboxEvent,
    ProcessedEvent,
    RagDocument,
    Thread,
    ThreadSummary,
    Turn,
)
from agents.storage import S3MediaStorageAdapter


class ThreadCreateCommandTests(TestCase):
    def test_create_thread_command_syncs_summary_and_emits_outbox_event(self):
        owner = HubUser.objects.create(owner_type=HubUser.OWNER_PUBLIC, visitor_id='vis_cmd_create')
        bus = EventBus(eager=False)

        thread = CreateThreadCommand().execute(
            owner=owner,
            agent_id=Thread.AGENT_CODING,
            title='CQRS Slice 1.3',
            id_correlation='cor_create_1',
            event_bus=bus,
        )

        self.assertEqual(thread.aggregate_version, 1)
        self.assertEqual(thread.title, 'CQRS Slice 1.3')
        self.assertTrue(thread.is_title_custom)

        summary = ThreadSummary.objects.get(thread_id=thread.thread_id)
        self.assertEqual(summary.owner_id, owner.id)
        self.assertEqual(summary.agent_id, Thread.AGENT_CODING)
        self.assertEqual(summary.title, 'CQRS Slice 1.3')
        self.assertTrue(summary.is_title_custom)
        self.assertFalse(summary.is_pinned)
        self.assertEqual(summary.last_aggregate_version, 1)

        outbox = OutboxEvent.objects.get(
            event_type='agents.thread.created',
            aggregate_id=str(thread.thread_id),
        )
        self.assertEqual(outbox.aggregate_type, 'thread')
        self.assertEqual(outbox.id_correlation, 'cor_create_1')
        self.assertEqual(outbox.payload['thread_id'], str(thread.thread_id))
        self.assertEqual(outbox.payload['owner_id'], str(owner.id))
        self.assertEqual(outbox.payload['agent_id'], Thread.AGENT_CODING)
        self.assertEqual(outbox.payload['title'], 'CQRS Slice 1.3')
        self.assertTrue(outbox.payload['is_title_custom'])
        self.assertEqual(outbox.payload['aggregate_version'], 1)


class ThreadUpdateCommandTests(TestCase):
    def test_update_thread_command_increments_version_syncs_summary_and_emits_event(self):
        owner = HubUser.objects.create(owner_type=HubUser.OWNER_PUBLIC, visitor_id='vis_cmd_update')
        bus = EventBus(eager=False)
        thread = CreateThreadCommand().execute(
            owner=owner,
            agent_id=Thread.AGENT_WEATHER,
            title='Initial',
            id_correlation='cor_u1',
            event_bus=bus,
        )

        renamed = UpdateThreadCommand().execute(
            owner=owner,
            thread_id=thread.thread_id,
            title='  Cairo Forecast  ',
            id_correlation='cor_u2',
            event_bus=bus,
        )
        self.assertEqual(renamed.aggregate_version, 2)
        self.assertEqual(renamed.title, 'Cairo Forecast')
        self.assertTrue(renamed.is_title_custom)

        summary = ThreadSummary.objects.get(thread_id=thread.thread_id)
        self.assertEqual(summary.title, 'Cairo Forecast')
        self.assertTrue(summary.is_title_custom)
        self.assertEqual(summary.last_aggregate_version, 2)

        pinned = UpdateThreadCommand().execute(
            owner=owner,
            thread_id=thread.thread_id,
            is_pinned=True,
            id_correlation='cor_u3',
            event_bus=bus,
        )
        self.assertEqual(pinned.aggregate_version, 3)
        self.assertTrue(pinned.is_pinned)

        summary.refresh_from_db()
        self.assertTrue(summary.is_pinned)
        self.assertEqual(summary.last_aggregate_version, 3)

        events = list(
            OutboxEvent.objects.filter(
                event_type='agents.thread.updated',
                aggregate_id=str(thread.thread_id),
            ).order_by('created_at')
        )
        self.assertEqual(len(events), 2)
        self.assertEqual(events[0].payload['aggregate_version'], 2)
        self.assertEqual(events[0].payload['title'], 'Cairo Forecast')
        self.assertEqual(events[0].id_correlation, 'cor_u2')
        self.assertEqual(events[1].payload['aggregate_version'], 3)
        self.assertTrue(events[1].payload['is_pinned'])
        self.assertEqual(events[1].id_correlation, 'cor_u3')

    def test_update_thread_command_validates_ownership_agent_and_title(self):
        owner = HubUser.objects.create(owner_type=HubUser.OWNER_PUBLIC, visitor_id='vis_u_own')
        other = HubUser.objects.create(owner_type=HubUser.OWNER_PUBLIC, visitor_id='vis_u_other')
        bus = EventBus(eager=False)
        thread = CreateThreadCommand().execute(
            owner=owner,
            agent_id=Thread.AGENT_CODING,
            id_correlation='cor_u_val',
            event_bus=bus,
        )

        with self.assertRaises(ThreadNotFoundError):
            UpdateThreadCommand().execute(
                owner=other,
                thread_id=thread.thread_id,
                title='Hijack',
                id_correlation='cor_u_val2',
                event_bus=bus,
            )

        with self.assertRaises(ImmutableAgentBindingError):
            UpdateThreadCommand().execute(
                owner=owner,
                thread_id=thread.thread_id,
                agent_id=Thread.AGENT_GENERAL,
                id_correlation='cor_u_val3',
                event_bus=bus,
            )

        with self.assertRaises(InvalidTitleError):
            UpdateThreadCommand().execute(
                owner=owner,
                thread_id=thread.thread_id,
                title='   ',
                id_correlation='cor_u_val4',
                event_bus=bus,
            )


class ThreadDeleteCommandTests(TestCase):
    def test_delete_thread_command_purges_checkpoints_captures_s3_targets_and_skips_inline_s3(self):
        owner = HubUser.objects.create(owner_type=HubUser.OWNER_PUBLIC, visitor_id='vis_cmd_del')
        bus = EventBus(eager=False)
        thread = CreateThreadCommand().execute(
            owner=owner,
            agent_id=Thread.AGENT_FOOD,
            title='To Delete',
            id_correlation='cor_d1',
            event_bus=bus,
        )
        thread = UpdateThreadCommand().execute(
            owner=owner,
            thread_id=thread.thread_id,
            title='Updated Before Delete',
            id_correlation='cor_d2',
            event_bus=bus,
        )
        Attachment.objects.create(
            owner=owner,
            thread=thread,
            kind=Attachment.KIND_IMAGE,
            filename='meal.png',
            mime_type='image/png',
            size_bytes=128,
            s3_key='hub/attachments/meal.png',
            s3_uri='s3://test-bucket/hub/attachments/meal.png',
        )
        RagDocument.objects.create(
            owner=owner,
            thread=thread,
            name='spec.pdf',
            s3_key='hub/rag/spec.pdf',
            s3_uri='s3://test-bucket/hub/rag/spec.pdf',
        )
        Turn.objects.create(
            thread=thread,
            role=Turn.ROLE_ASSISTANT,
            content='Artifact',
            artifacts=[{'s3_uri': 's3://test-bucket/hub/generated/img1.png', 's3_key': 'hub/generated/img1.png'}],
        )

        mock_storage = MagicMock()
        with (
            patch('agents.storage.get_media_storage', return_value=mock_storage),
            patch('agents.commands.threads.purge_langgraph_checkpoints') as mock_purge,
        ):
            captured = DeleteThreadCommand().execute(
                owner=owner,
                thread_id=thread.thread_id,
                id_correlation='cor_d3',
                event_bus=bus,
            )

        mock_storage.delete_objects.assert_not_called()
        mock_purge.assert_called_once_with([str(thread.thread_id)])
        self.assertFalse(Thread.objects.filter(thread_id=thread.thread_id).exists())
        self.assertFalse(ThreadSummary.objects.filter(thread_id=thread.thread_id).exists())
        self.assertFalse(Attachment.objects.filter(thread_id=thread.thread_id).exists())
        self.assertFalse(RagDocument.objects.filter(thread_id=thread.thread_id).exists())

        self.assertEqual(len(captured), 3)
        outbox = OutboxEvent.objects.get(
            event_type='agents.thread.deleted',
            aggregate_id=str(thread.thread_id),
        )
        self.assertEqual(outbox.id_correlation, 'cor_d3')
        self.assertEqual(outbox.payload['thread_id'], str(thread.thread_id))
        self.assertEqual(outbox.payload['owner_id'], str(owner.id))
        self.assertEqual(outbox.payload['aggregate_version'], 3)
        self.assertEqual(set(outbox.payload['s3_targets']), set(captured))
        self.assertTrue(any('meal.png' in t for t in outbox.payload['s3_targets']))
        self.assertTrue(any('spec.pdf' in t for t in outbox.payload['s3_targets']))
        self.assertTrue(any('img1.png' in t for t in outbox.payload['s3_targets']))


class S3CleanupConsumerTests(TestCase):
    def test_s3_cleanup_consumer_deletes_targets_and_is_idempotent(self):
        owner = HubUser.objects.create(owner_type=HubUser.OWNER_PUBLIC, visitor_id='vis_s3_idem')
        bus = EventBus(eager=False)
        thread = CreateThreadCommand().execute(
            owner=owner,
            agent_id=Thread.AGENT_FOOD,
            id_correlation='cor_s3_1',
            event_bus=bus,
        )
        Attachment.objects.create(
            owner=owner,
            thread=thread,
            kind=Attachment.KIND_IMAGE,
            filename='meal.png',
            mime_type='image/png',
            size_bytes=64,
            s3_key='hub/attachments/meal.png',
            s3_uri='s3://test-bucket/hub/attachments/meal.png',
        )

        DeleteThreadCommand().execute(
            owner=owner,
            thread_id=thread.thread_id,
            id_correlation='cor_s3_del',
            event_bus=bus,
        )
        outbox = OutboxEvent.objects.get(
            event_type='agents.thread.deleted',
            aggregate_id=str(thread.thread_id),
        )

        mock_client = MagicMock()
        mock_client.delete_objects.return_value = {'Deleted': [{'Key': 'hub/attachments/meal.png'}]}
        adapter = S3MediaStorageAdapter(bucket='test-bucket', s3_client=mock_client)

        with patch('agents.storage.get_media_storage', return_value=adapter):
            first = consume_outbox_event(
                event_id=outbox.event_id,
                consumer_name='s3_cleanup',
                eager=True,
            )
            second = consume_outbox_event(
                event_id=outbox.event_id,
                consumer_name='s3_cleanup',
                eager=True,
            )

        self.assertEqual(first, ConsumeStatus.PROCESSED)
        self.assertEqual(second, ConsumeStatus.DUPLICATE)
        mock_client.delete_objects.assert_called_once()
        self.assertTrue(
            ProcessedEvent.objects.filter(
                event_id=outbox.event_id,
                consumer_name='s3_cleanup',
            ).exists()
        )

    def test_s3_cleanup_consumer_retries_transient_error_then_dead_letters(self):
        owner = HubUser.objects.create(owner_type=HubUser.OWNER_PUBLIC, visitor_id='vis_s3_retry')
        bus = EventBus(eager=False)
        thread = CreateThreadCommand().execute(
            owner=owner,
            agent_id=Thread.AGENT_GENERAL,
            id_correlation='cor_s3_r1',
            event_bus=bus,
        )
        Attachment.objects.create(
            owner=owner,
            thread=thread,
            kind=Attachment.KIND_IMAGE,
            filename='retry.png',
            mime_type='image/png',
            size_bytes=64,
            s3_key='hub/attachments/retry.png',
            s3_uri='s3://test-bucket/hub/attachments/retry.png',
        )
        DeleteThreadCommand().execute(
            owner=owner,
            thread_id=thread.thread_id,
            id_correlation='cor_s3_r_del',
            event_bus=bus,
        )
        outbox = OutboxEvent.objects.get(
            event_type='agents.thread.deleted',
            aggregate_id=str(thread.thread_id),
        )

        mock_storage = MagicMock()
        mock_storage.delete_objects.side_effect = OSError('S3 temporary timeout')

        with patch('agents.storage.get_media_storage', return_value=mock_storage):
            status = consume_outbox_event(
                event_id=outbox.event_id,
                consumer_name='s3_cleanup',
                eager=True,
            )

        self.assertEqual(status, ConsumeStatus.DEAD_LETTERED)
        self.assertEqual(mock_storage.delete_objects.call_count, 4)
        dlq = DeadLetterEvent.objects.get(
            event_id=outbox.event_id,
            consumer_name='s3_cleanup',
        )
        self.assertEqual(dlq.error_class, DeadLetterEvent.ERROR_TRANSIENT)
        self.assertEqual(dlq.id_correlation, 'cor_s3_r_del')
        self.assertFalse(
            ProcessedEvent.objects.filter(
                event_id=outbox.event_id,
                consumer_name='s3_cleanup',
            ).exists()
        )

    def test_s3_cleanup_consumer_dead_letters_permanent_error_immediately(self):
        owner = HubUser.objects.create(owner_type=HubUser.OWNER_PUBLIC, visitor_id='vis_s3_perm')
        bus = EventBus(eager=False)
        thread = CreateThreadCommand().execute(
            owner=owner,
            agent_id=Thread.AGENT_GENERAL,
            id_correlation='cor_s3_p1',
            event_bus=bus,
        )
        Attachment.objects.create(
            owner=owner,
            thread=thread,
            kind=Attachment.KIND_IMAGE,
            filename='perm.png',
            mime_type='image/png',
            size_bytes=64,
            s3_key='hub/attachments/perm.png',
            s3_uri='s3://test-bucket/hub/attachments/perm.png',
        )
        DeleteThreadCommand().execute(
            owner=owner,
            thread_id=thread.thread_id,
            id_correlation='cor_s3_p_del',
            event_bus=bus,
        )
        outbox = OutboxEvent.objects.get(
            event_type='agents.thread.deleted',
            aggregate_id=str(thread.thread_id),
        )

        mock_storage = MagicMock()
        mock_storage.delete_objects.side_effect = PermanentEventError('AccessDenied')

        with patch('agents.storage.get_media_storage', return_value=mock_storage):
            status = consume_outbox_event(
                event_id=outbox.event_id,
                consumer_name='s3_cleanup',
                eager=True,
            )

        self.assertEqual(status, ConsumeStatus.DEAD_LETTERED)
        self.assertEqual(mock_storage.delete_objects.call_count, 1)
        dlq = DeadLetterEvent.objects.get(
            event_id=outbox.event_id,
            consumer_name='s3_cleanup',
        )
        self.assertEqual(dlq.error_class, DeadLetterEvent.ERROR_PERMANENT)


class ThreadLifecycleHTTPTests(APITestCase):
    def test_thread_http_lifecycle_syncs_sidebar_and_emits_outbox_without_inline_s3(self):
        mock_storage = MagicMock()

        create_resp = self.client.post(
            '/api/threads',
            {'agent_id': 'coding', 'title': 'Initial HTTP Thread'},
            format='json',
            HTTP_X_CORRELATION_ID='cor_http_1',
        )
        self.assertEqual(create_resp.status_code, 201)
        thread_id = create_resp.json()['id']

        list_after_create = self.client.get('/api/threads')
        self.assertEqual(list_after_create.status_code, 200)
        threads = list_after_create.json()['threads']
        self.assertEqual(len(threads), 1)
        self.assertEqual(threads[0]['id'], thread_id)
        self.assertEqual(threads[0]['title'], 'Initial HTTP Thread')

        patch_resp = self.client.patch(
            f'/api/threads/{thread_id}',
            {'title': 'Renamed HTTP Thread', 'is_pinned': True},
            format='json',
            HTTP_X_CORRELATION_ID='cor_http_2',
        )
        self.assertEqual(patch_resp.status_code, 200)

        list_after_patch = self.client.get('/api/threads')
        self.assertEqual(list_after_patch.status_code, 200)
        patched_summary = list_after_patch.json()['threads'][0]
        self.assertEqual(patched_summary['title'], 'Renamed HTTP Thread')
        self.assertTrue(patched_summary['is_pinned'])

        thread = Thread.objects.get(thread_id=thread_id)
        self.assertEqual(thread.aggregate_version, 2)
        Attachment.objects.create(
            owner=thread.owner,
            thread=thread,
            kind=Attachment.KIND_IMAGE,
            filename='http.png',
            mime_type='image/png',
            size_bytes=32,
            s3_key='hub/attachments/http.png',
            s3_uri='s3://test-bucket/hub/attachments/http.png',
        )

        with patch('agents.storage.get_media_storage', return_value=mock_storage):
            del_resp = self.client.delete(
                f'/api/threads/{thread_id}',
                HTTP_X_CORRELATION_ID='cor_http_3',
            )
        self.assertEqual(del_resp.status_code, 204)
        mock_storage.delete_objects.assert_not_called()

        list_after_delete = self.client.get('/api/threads')
        self.assertEqual(list_after_delete.status_code, 200)
        self.assertEqual(list_after_delete.json()['threads'], [])

        self.assertTrue(
            OutboxEvent.objects.filter(
                event_type='agents.thread.created',
                aggregate_id=thread_id,
                id_correlation='cor_http_1',
            ).exists()
        )
        self.assertTrue(
            OutboxEvent.objects.filter(
                event_type='agents.thread.updated',
                aggregate_id=thread_id,
                id_correlation='cor_http_2',
            ).exists()
        )
        del_outbox = OutboxEvent.objects.get(
            event_type='agents.thread.deleted',
            aggregate_id=thread_id,
            id_correlation='cor_http_3',
        )
        self.assertEqual(del_outbox.payload['aggregate_version'], 3)
        self.assertTrue(any('http.png' in t for t in del_outbox.payload['s3_targets']))
