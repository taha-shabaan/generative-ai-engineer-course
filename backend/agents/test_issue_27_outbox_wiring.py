"""Tests for Slice 1.4 (#27): Guest merge, expired Guest Sandbox cleanup, and Turn outbox wiring."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
import uuid
from datetime import timedelta
from unittest.mock import MagicMock, patch

from django.core.management import call_command
from django.db import connection
from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APITestCase

from agents.commands import CreateThreadCommand, UpdateThreadCommand
from agents.events.bus import EventBus, use_eager_event_bus
from agents.identity import VISITOR_COOKIE_NAME, sign_visitor_id
from agents.models import (
    Attachment,
    HubUser,
    OutboxEvent,
    ProcessedEvent,
    RagDocument,
    Thread,
    ThreadSummary,
    Turn,
)
from agents.tasks import cleanup_expired_guest_sandboxes
from agents.turn_runner import TurnRunner


def _make_hs256_jwt(payload: dict, secret: str) -> str:
    def _b64url(data: bytes) -> str:
        return base64.urlsafe_b64encode(data).rstrip(b'=').decode('ascii')

    header_b64 = _b64url(json.dumps({'alg': 'HS256', 'typ': 'JWT'}).encode('utf-8'))
    payload_b64 = _b64url(json.dumps(payload).encode('utf-8'))
    signing_input = f'{header_b64}.{payload_b64}'.encode('ascii')
    sig = hmac.new(secret.encode('utf-8'), signing_input, hashlib.sha256).digest()
    return f'{header_b64}.{payload_b64}.{_b64url(sig)}'


class GuestMergeOutboxTests(APITestCase):
    def test_oauth_merge_reassigns_threads_and_summaries_and_emits_outbox_event(self):
        guest = HubUser.objects.create(
            owner_type=HubUser.OWNER_PUBLIC,
            visitor_id='vis_merge_27',
        )
        bus = EventBus(eager=False)
        t1 = CreateThreadCommand().execute(
            owner=guest,
            agent_id=Thread.AGENT_WEATHER,
            title='Guest Weather',
            id_correlation='cor_g1',
            event_bus=bus,
        )
        t2 = CreateThreadCommand().execute(
            owner=guest,
            agent_id=Thread.AGENT_CODING,
            title='Guest Code',
            id_correlation='cor_g2',
            event_bus=bus,
        )
        t2 = UpdateThreadCommand().execute(
            owner=guest,
            thread_id=t2.thread_id,
            is_pinned=True,
            id_correlation='cor_g3',
            event_bus=bus,
        )

        self.client.cookies[VISITOR_COOKIE_NAME] = sign_visitor_id(guest.visitor_id)
        jwt_secret = 'test-supabase-jwt-secret-32-bytes-minimum'
        token = _make_hs256_jwt(
            {
                'sub': 'google-oauth-sub-issue-27',
                'email': 'merge27@example.com',
                'user_metadata': {'full_name': 'Merge User'},
                'exp': int(time.time()) + 3600,
            },
            jwt_secret,
        )

        with override_settings(SUPABASE_JWT_SECRET=jwt_secret):
            resp = self.client.post(
                '/api/auth/oauth',
                {'access_token': token},
                format='json',
                HTTP_X_CORRELATION_ID='cor_merge_27',
            )

        self.assertEqual(resp.status_code, 200)
        oauth_user = HubUser.objects.get(oauth_sub='google-oauth-sub-issue-27')
        self.assertFalse(HubUser.objects.filter(id=guest.id).exists())

        self.assertEqual(Thread.objects.filter(owner=oauth_user).count(), 2)
        self.assertEqual(ThreadSummary.objects.filter(owner=oauth_user).count(), 2)

        outbox = OutboxEvent.objects.get(
            event_type='agents.threads.merged',
            id_correlation='cor_merge_27',
        )
        self.assertEqual(outbox.payload['source_owner_id'], str(guest.id))
        self.assertEqual(outbox.payload['target_owner_id'], str(oauth_user.id))
        self.assertEqual(
            set(outbox.payload['merged_thread_ids']),
            {str(t1.thread_id), str(t2.thread_id)},
        )
        self.assertGreaterEqual(outbox.payload['aggregate_version'], 2)

        list_resp = self.client.get('/api/threads')
        self.assertEqual(list_resp.status_code, 200)
        self.assertEqual(
            {item['id'] for item in list_resp.json()['threads']},
            {str(t1.thread_id), str(t2.thread_id)},
        )


def _seed_checkpoint_rows(cursor, thread_ids: list[str]) -> None:
    for tid in thread_ids:
        cursor.execute(
            """
            INSERT INTO checkpoints (thread_id, checkpoint_ns, checkpoint_id, parent_checkpoint_id, type, checkpoint, metadata)
            VALUES (%s, '', 'cp_1', NULL, 'msgpack', '{}'::jsonb, '{}'::jsonb)
            ON CONFLICT DO NOTHING
            """,
            [tid],
        )
        cursor.execute(
            """
            INSERT INTO checkpoint_blobs (thread_id, checkpoint_ns, channel, version, type, blob)
            VALUES (%s, '', 'messages', '1', 'empty', NULL)
            ON CONFLICT DO NOTHING
            """,
            [tid],
        )
        cursor.execute(
            """
            INSERT INTO checkpoint_writes (thread_id, checkpoint_ns, checkpoint_id, task_id, idx, channel, type, blob)
            VALUES (%s, '', 'cp_1', 'task_1', 0, 'messages', 'empty', '\\x'::bytea)
            ON CONFLICT DO NOTHING
            """,
            [tid],
        )


class ExpiredGuestCleanupOutboxTests(APITestCase):
    def _create_expired_guest_with_media(self):
        guest = HubUser.objects.create(
            owner_type=HubUser.OWNER_PUBLIC,
            visitor_id=f'vis_exp_{uuid.uuid4().hex[:8]}',
        )
        HubUser.objects.filter(id=guest.id).update(
            last_active_at=timezone.now() - timedelta(days=20),
        )
        thread = CreateThreadCommand().execute(
            owner=guest,
            agent_id=Thread.AGENT_IMAGE,
            title='Expired Guest Thread',
            id_correlation='cor_exp_seed',
            event_bus=EventBus(eager=False),
        )
        Turn.objects.create(
            thread=thread,
            role=Turn.ROLE_ASSISTANT,
            content='Generated image',
            artifacts=[{'id': 'art_1', 'kind': 'preview', 's3_uri': 's3://bucket/generated/a.png'}],
        )
        Attachment.objects.create(
            id=f'att_{uuid.uuid4().hex[:10]}',
            owner=guest,
            thread=thread,
            kind=Attachment.KIND_IMAGE,
            filename='thread.png',
            mime_type='image/png',
            size_bytes=123,
            s3_uri='s3://bucket/uploads/thread.png',
        )
        Attachment.objects.create(
            id=f'att_{uuid.uuid4().hex[:10]}',
            owner=guest,
            thread=None,
            kind=Attachment.KIND_IMAGE,
            filename='orphan.png',
            mime_type='image/png',
            size_bytes=123,
            s3_uri='s3://bucket/uploads/orphan.png',
        )
        RagDocument.objects.create(
            owner=guest,
            thread=None,
            name='orphan.pdf',
            s3_uri='s3://bucket/rag/orphan.pdf',
        )
        with connection.cursor() as cursor:
            _seed_checkpoint_rows(cursor, [str(thread.thread_id)])
        return guest, thread

    def test_beat_task_defers_s3_deletion_to_outbox_and_purges_db_atomically(self):
        guest, thread = self._create_expired_guest_with_media()
        tid = str(thread.thread_id)
        mock_storage = MagicMock()

        with use_eager_event_bus(False), patch('agents.storage.get_media_storage', return_value=mock_storage):
            cleanup_expired_guest_sandboxes(ttl_days=14)

        mock_storage.delete_objects.assert_not_called()
        self.assertFalse(HubUser.objects.filter(id=guest.id).exists())
        self.assertFalse(Thread.objects.filter(thread_id=tid).exists())
        self.assertFalse(ThreadSummary.objects.filter(thread_id=tid).exists())

        with connection.cursor() as cursor:
            cursor.execute('SELECT COUNT(*) FROM checkpoints WHERE thread_id = %s', [tid])
            self.assertEqual(cursor.fetchone()[0], 0)

        outbox = OutboxEvent.objects.get(event_type='agents.guest_sandbox.expired')
        self.assertIn(str(guest.id), outbox.payload['expired_owner_ids'])
        self.assertIn(tid, outbox.payload['deleted_thread_ids'])
        self.assertEqual(
            set(outbox.payload['s3_targets']),
            {
                's3://bucket/generated/a.png',
                's3://bucket/uploads/thread.png',
                's3://bucket/uploads/orphan.png',
                's3://bucket/rag/orphan.pdf',
            },
        )

    def test_management_command_deletes_thread_and_non_thread_s3_via_async_consumer(self):
        guest, thread = self._create_expired_guest_with_media()
        tid = str(thread.thread_id)
        mock_storage = MagicMock()
        mock_storage.delete_objects.return_value = 4

        with (
            use_eager_event_bus(True),
            self.captureOnCommitCallbacks(execute=True),
            patch('agents.storage.get_media_storage', return_value=mock_storage),
        ):
            call_command('cleanup_expired_guests', days=14)

        self.assertFalse(HubUser.objects.filter(id=guest.id).exists())
        self.assertFalse(ThreadSummary.objects.filter(thread_id=tid).exists())
        mock_storage.delete_objects.assert_called_once()
        deleted_uris = set(mock_storage.delete_objects.call_args[0][0])
        self.assertEqual(
            deleted_uris,
            {
                's3://bucket/generated/a.png',
                's3://bucket/uploads/thread.png',
                's3://bucket/uploads/orphan.png',
                's3://bucket/rag/orphan.pdf',
            },
        )
        outbox = OutboxEvent.objects.get(event_type='agents.guest_sandbox.expired')
        self.assertTrue(
            ProcessedEvent.objects.filter(
                event_id=outbox.event_id,
                consumer_name='s3_cleanup',
            ).exists()
        )


class TurnRunnerOutboxTests(APITestCase):
    def test_first_turn_completion_syncs_summary_headers_emits_outbox_and_updates_search(self):
        guest = HubUser.objects.create(
            owner_type=HubUser.OWNER_PUBLIC,
            visitor_id=f'vis_turn_{uuid.uuid4().hex[:8]}',
        )

        def fake_catalog():
            return {
                'cloud': [
                    {
                        'id': 'gpt-4o-mini',
                        'name': 'GPT-4o mini',
                        'provider': 'OpenAI',
                        'tier': 'cloud',
                        'available': True,
                        'capabilities': {'tools': True, 'vision': True},
                    }
                ],
                'local': [],
                'local_runtime': {'status': 'offline', 'engine': None},
            }

        def fake_streamer(**kwargs):
            yield {'type': 'token.delta', 'delta': 'Nile river weather '}
            yield {'type': 'token.delta', 'delta': 'forecast is sunny today'}

        runner = TurnRunner(
            catalog_provider=fake_catalog,
            completion_streamer=fake_streamer,
            title_refiner=lambda first_msg, reply: 'Weather forecast cairo',
        )

        with use_eager_event_bus(True), self.captureOnCommitCallbacks(execute=True):
            prepared = runner.prepare_turn(
                hub_user=guest,
                payload={
                    'agent_id': 'general',
                    'model_id': 'gpt-4o-mini',
                    'message': 'What is the weather forecast in Cairo?',
                },
                correlation_id='cor_turn_27',
            )
            events = list(runner.stream_turn(prepared, correlation_id='cor_turn_27'))

        self.assertEqual(events[-1]['type'], 'turn.completed')
        tid = str(prepared.thread.thread_id)

        summary = ThreadSummary.objects.get(thread_id=tid)
        self.assertEqual(summary.title, 'Weather forecast cairo')
        self.assertEqual(summary.turn_count, 2)
        self.assertEqual(summary.last_message_preview, 'Nile river weather forecast is sunny today')
        self.assertIn('Nile river', summary.search_text)

        outbox = OutboxEvent.objects.get(
            event_type='agents.turn.completed',
            aggregate_id=tid,
            id_correlation='cor_turn_27',
        )
        self.assertTrue(
            ProcessedEvent.objects.filter(
                event_id=outbox.event_id,
                consumer_name='thread_summary',
            ).exists()
        )

        self.client.cookies[VISITOR_COOKIE_NAME] = sign_visitor_id(guest.visitor_id)
        search_resp = self.client.get('/api/threads?q=Nile')
        self.assertEqual(search_resp.status_code, 200)
        returned = search_resp.json()['threads']
        self.assertEqual(len(returned), 1)
        self.assertEqual(returned[0]['id'], tid)
        self.assertEqual(returned[0]['turn_count'], 2)
        self.assertEqual(
            returned[0]['last_message_preview'],
            'Nile river weather forecast is sunny today',
        )
