import importlib
import uuid

from django.apps import apps
from django.contrib import admin
from django.contrib.postgres.indexes import GinIndex
from django.contrib.postgres.search import SearchQuery, SearchVectorField
from django.core.management import call_command
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import RequestFactory, TestCase
from rest_framework.test import APITestCase

from datetime import datetime, timedelta, timezone as dt_timezone

from agents.events.bus import EventBus, consume_outbox_event, use_eager_event_bus
from agents.models import HubUser, ProcessedEvent, Thread, ThreadSummary, Turn


class ThreadSummaryModelAndAdminTests(TestCase):
    def test_thread_summary_model_fields_and_gin_index(self):
        owner = HubUser.objects.create(owner_type=HubUser.OWNER_PUBLIC, visitor_id='vis_summary_1')
        tid = uuid.uuid4()
        summary = ThreadSummary.objects.create(
            thread_id=tid,
            owner=owner,
            agent_id='coding',
            title='CQRS Architecture',
            is_title_custom=True,
            is_pinned=True,
            turn_count=4,
            last_message_preview='Here is the outbox pattern.',
            search_text='CQRS Architecture Here is the outbox pattern.',
            last_aggregate_version=3,
        )

        self.assertEqual(summary.thread_id, tid)
        self.assertEqual(summary.owner_id, owner.id)
        self.assertEqual(summary.agent_id, 'coding')
        self.assertEqual(summary.title, 'CQRS Architecture')
        self.assertTrue(summary.is_title_custom)
        self.assertTrue(summary.is_pinned)
        self.assertEqual(summary.turn_count, 4)
        self.assertEqual(summary.last_message_preview, 'Here is the outbox pattern.')
        self.assertEqual(summary.last_aggregate_version, 3)
        self.assertIsNotNone(summary.created_at)
        self.assertIsNotNone(summary.updated_at)

        field = ThreadSummary._meta.get_field('search_vector')
        self.assertIsInstance(field, SearchVectorField)
        gin_indexes = [idx for idx in ThreadSummary._meta.indexes if isinstance(idx, GinIndex)]
        self.assertTrue(any('search_vector' in idx.fields for idx in gin_indexes))

    def test_thread_summary_registered_read_only_in_admin(self):
        request = RequestFactory().get('/admin/')
        self.assertIn(ThreadSummary, admin.site._registry)
        model_admin = admin.site._registry[ThreadSummary]
        self.assertFalse(model_admin.has_add_permission(request))
        self.assertFalse(model_admin.has_change_permission(request, None))
        self.assertFalse(model_admin.has_delete_permission(request, None))


class ThreadSummaryBackfillAndRebuildTests(TestCase):
    def test_backfill_migration_is_idempotent_and_populates_existing_threads(self):
        owner = HubUser.objects.create(owner_type=HubUser.OWNER_PUBLIC, visitor_id='vis_backfill')
        thread = Thread.objects.create(
            owner=owner,
            agent_id='weather',
            title='Cairo Weather',
            is_pinned=True,
        )
        Turn.objects.create(thread=thread, role='user', content='What is the forecast for Cairo?')
        Turn.objects.create(thread=thread, role='assistant', content='Sunny and warm all week.')

        ThreadSummary.objects.filter(thread_id=thread.thread_id).delete()

        migration_mod = importlib.import_module('agents.migrations.0012_backfill_thread_summaries')
        with connection.schema_editor() as schema_editor:
            migration_mod.backfill_thread_summaries(apps, schema_editor)
            # Second run must be idempotent
            migration_mod.backfill_thread_summaries(apps, schema_editor)

        summary = ThreadSummary.objects.get(thread_id=thread.thread_id)
        self.assertEqual(summary.owner_id, owner.id)
        self.assertEqual(summary.agent_id, 'weather')
        self.assertEqual(summary.title, 'Cairo Weather')
        self.assertTrue(summary.is_pinned)
        self.assertEqual(summary.turn_count, 2)
        self.assertEqual(summary.last_message_preview, 'Sunny and warm all week.')
        self.assertNotIn('Cairo Weather', summary.search_text)
        self.assertIn('forecast for Cairo', summary.search_text)
        self.assertTrue(
            ThreadSummary.objects.filter(
                thread_id=thread.thread_id,
                search_vector=SearchQuery('Cairo', config='english'),
            ).exists()
        )
        self.assertTrue(
            ThreadSummary.objects.filter(
                thread_id=thread.thread_id,
                search_vector=SearchQuery('forecast', config='english'),
            ).exists()
        )

    def test_rebuild_read_models_command_rebuilds_summaries_and_prunes_stale_rows(self):
        owner = HubUser.objects.create(owner_type=HubUser.OWNER_PUBLIC, visitor_id='vis_rebuild')
        thread = Thread.objects.create(
            owner=owner,
            agent_id='coding',
            title='Postgres Indexing',
        )
        Turn.objects.create(thread=thread, role='user', content='Explain GIN indexes in Postgres.')

        stale_id = uuid.uuid4()
        ThreadSummary.objects.create(
            thread_id=stale_id,
            owner=owner,
            agent_id='general',
            title='Orphaned Summary',
        )

        call_command('rebuild_read_models')

        self.assertFalse(ThreadSummary.objects.filter(thread_id=stale_id).exists())
        summary = ThreadSummary.objects.get(thread_id=thread.thread_id)
        self.assertEqual(summary.turn_count, 1)
        self.assertEqual(summary.last_message_preview, 'Explain GIN indexes in Postgres.')
        self.assertTrue(
            ThreadSummary.objects.filter(
                thread_id=thread.thread_id,
                search_vector=SearchQuery('indexes', config='english'),
            ).exists()
        )


class ThreadSummaryConsumerTests(TestCase):
    def test_thread_lifecycle_events_update_summary_idempotently_and_ignore_out_of_order(self):
        owner = HubUser.objects.create(owner_type=HubUser.OWNER_PUBLIC, visitor_id='vis_consumer_1')
        tid = uuid.uuid4()
        base_time = datetime(2026, 12, 5, 10, 0, 0, tzinfo=dt_timezone.utc)

        with use_eager_event_bus(True):
            bus = EventBus()
            bus.publish(
                'agents.thread.created',
                aggregate_type='thread',
                aggregate_id=str(tid),
                id_correlation='cor_ts_1',
                occurred_at=base_time,
                payload={
                    'thread_id': str(tid),
                    'owner_id': str(owner.id),
                    'agent_id': 'coding',
                    'title': 'Initial Title',
                    'is_pinned': False,
                    'is_title_custom': False,
                    'aggregate_version': 1,
                },
            )
            summary = ThreadSummary.objects.get(thread_id=tid)
            self.assertEqual(summary.title, 'Initial Title')
            self.assertEqual(summary.last_aggregate_version, 1)

            v3_outbox = bus.publish(
                'agents.thread.updated',
                aggregate_type='thread',
                aggregate_id=str(tid),
                id_correlation='cor_ts_2',
                occurred_at=base_time + timedelta(seconds=20),
                payload={
                    'thread_id': str(tid),
                    'owner_id': str(owner.id),
                    'title': 'Updated v3',
                    'is_pinned': True,
                    'is_title_custom': True,
                    'aggregate_version': 3,
                },
            )
            summary.refresh_from_db()
            self.assertEqual(summary.title, 'Updated v3')
            self.assertTrue(summary.is_pinned)
            self.assertEqual(summary.last_aggregate_version, 3)

            # Out-of-order v2 event must be ignored
            bus.publish(
                'agents.thread.updated',
                aggregate_type='thread',
                aggregate_id=str(tid),
                id_correlation='cor_ts_3',
                occurred_at=base_time + timedelta(seconds=10),
                payload={
                    'thread_id': str(tid),
                    'owner_id': str(owner.id),
                    'title': 'Stale v2',
                    'is_pinned': False,
                    'aggregate_version': 2,
                },
            )
            summary.refresh_from_db()
            self.assertEqual(summary.title, 'Updated v3')
            self.assertTrue(summary.is_pinned)
            self.assertEqual(summary.last_aggregate_version, 3)

            # Duplicate delivery of v3 is idempotently skipped via ProcessedEvent
            self.assertTrue(
                ProcessedEvent.objects.filter(
                    event_id=v3_outbox.event_id,
                    consumer_name='thread_summary',
                ).exists()
            )
            self.assertEqual(
                consume_outbox_event(
                    event_id=v3_outbox.event_id,
                    consumer_name='thread_summary',
                    eager=True,
                ),
                'duplicate',
            )

            # Delete event removes ThreadSummary
            bus.publish(
                'agents.thread.deleted',
                aggregate_type='thread',
                aggregate_id=str(tid),
                id_correlation='cor_ts_4',
                occurred_at=base_time + timedelta(seconds=30),
                payload={
                    'thread_id': str(tid),
                    'owner_id': str(owner.id),
                    's3_targets': [],
                    'aggregate_version': 4,
                },
            )
            self.assertFalse(ThreadSummary.objects.filter(thread_id=tid).exists())

    def test_turn_completed_updates_counts_preview_search_vector_and_ignores_stale_version(self):
        owner = HubUser.objects.create(owner_type=HubUser.OWNER_PUBLIC, visitor_id='vis_consumer_2')
        tid = uuid.uuid4()
        base_time = datetime(2026, 12, 5, 11, 0, 0, tzinfo=dt_timezone.utc)

        with use_eager_event_bus(True):
            bus = EventBus()
            bus.publish(
                'agents.thread.created',
                aggregate_type='thread',
                aggregate_id=str(tid),
                id_correlation='cor_turn_1',
                occurred_at=base_time,
                payload={
                    'thread_id': str(tid),
                    'owner_id': str(owner.id),
                    'agent_id': 'coding',
                    'title': 'Search Optimization',
                    'aggregate_version': 1,
                },
            )
            bus.publish(
                'agents.turn.completed',
                aggregate_type='thread',
                aggregate_id=str(tid),
                id_correlation='cor_turn_2',
                occurred_at=base_time + timedelta(seconds=5),
                payload={
                    'thread_id': str(tid),
                    'turn_id': str(uuid.uuid4()),
                    'owner_id': str(owner.id),
                    'agent_id': 'coding',
                    'role': 'assistant',
                    'content_preview': 'PostgreSQL GIN indexing guide for fast queries.',
                    'turn_count': 2,
                    'aggregate_version': 2,
                },
            )
            summary = ThreadSummary.objects.get(thread_id=tid)
            self.assertEqual(summary.turn_count, 2)
            self.assertEqual(
                summary.last_message_preview,
                'PostgreSQL GIN indexing guide for fast queries.',
            )
            self.assertTrue(
                ThreadSummary.objects.filter(
                    thread_id=tid,
                    search_vector=SearchQuery('indexes', config='english'),
                ).exists()
            )

            # Out-of-order turn event (version 1 <= current 2) must be ignored
            bus.publish(
                'agents.turn.completed',
                aggregate_type='thread',
                aggregate_id=str(tid),
                id_correlation='cor_turn_3',
                occurred_at=base_time + timedelta(seconds=1),
                payload={
                    'thread_id': str(tid),
                    'turn_id': str(uuid.uuid4()),
                    'owner_id': str(owner.id),
                    'agent_id': 'coding',
                    'role': 'user',
                    'content_preview': 'Stale message',
                    'turn_count': 99,
                    'aggregate_version': 1,
                },
            )
            summary.refresh_from_db()
            self.assertEqual(summary.turn_count, 2)
            self.assertEqual(
                summary.last_message_preview,
                'PostgreSQL GIN indexing guide for fast queries.',
            )

    def test_threads_merged_and_guest_sandbox_expired_consumers(self):
        guest = HubUser.objects.create(owner_type=HubUser.OWNER_PUBLIC, visitor_id='vis_guest_merge')
        oauth = HubUser.objects.create(
            owner_type=HubUser.OWNER_OAUTH,
            oauth_sub='sub_oauth_merge',
            email='merge@example.com',
        )
        tid1 = uuid.uuid4()
        tid2 = uuid.uuid4()
        ThreadSummary.objects.create(
            thread_id=tid1,
            owner=guest,
            agent_id='general',
            title='Guest Thread 1',
            last_aggregate_version=1,
        )
        ThreadSummary.objects.create(
            thread_id=tid2,
            owner=guest,
            agent_id='weather',
            title='Guest Thread 2',
            last_aggregate_version=1,
        )

        with use_eager_event_bus(True):
            bus = EventBus()
            outbox = bus.publish(
                'agents.threads.merged',
                aggregate_type='hub_user',
                aggregate_id=str(oauth.id),
                id_correlation='cor_merge_1',
                payload={
                    'source_owner_id': str(guest.id),
                    'target_owner_id': str(oauth.id),
                    'merged_thread_ids': [str(tid1), str(tid2)],
                    'aggregate_version': 5,
                },
            )
            self.assertEqual(outbox.aggregate_version, 5)
            self.assertEqual(ThreadSummary.objects.filter(owner=oauth).count(), 2)
            self.assertEqual(ThreadSummary.objects.filter(owner=guest).count(), 0)
            # Per-thread monotonic version ordering is preserved (not overwritten to global 5)
            self.assertEqual(
                ThreadSummary.objects.get(thread_id=tid1).last_aggregate_version,
                1,
            )
            self.assertEqual(
                ThreadSummary.objects.get(thread_id=tid2).last_aggregate_version,
                1,
            )

            bus.publish(
                'agents.guest_sandbox.expired',
                aggregate_type='hub_user',
                aggregate_id=str(oauth.id),
                id_correlation='cor_expire_1',
                payload={
                    'expired_owner_ids': [],
                    'deleted_thread_ids': [str(tid1)],
                    's3_targets': [],
                },
            )
            self.assertFalse(ThreadSummary.objects.filter(thread_id=tid1).exists())
            self.assertTrue(ThreadSummary.objects.filter(thread_id=tid2).exists())


class ThreadSummaryQueryApiTests(APITestCase):
    def test_get_threads_queries_summary_omits_turns_by_default_and_supports_include_turns(self):
        me = self.client.get('/api/auth/me')
        visitor = HubUser.objects.get(visitor_id=me.json()['owner_id'])

        thread = Thread.objects.create(
            owner=visitor,
            agent_id='coding',
            title='Outbox Pattern',
            is_pinned=True,
        )
        Turn.objects.create(thread=thread, role='user', content='Explain transactional outbox')
        Turn.objects.create(thread=thread, role='assistant', content='Persist events atomically.')
        call_command('rebuild_read_models')

        list_resp = self.client.get('/api/threads')
        self.assertEqual(list_resp.status_code, 200)
        threads = list_resp.json()['threads']
        self.assertEqual(len(threads), 1)
        item = threads[0]
        self.assertEqual(item['id'], str(thread.thread_id))
        self.assertEqual(item['turn_count'], 2)
        self.assertEqual(item['last_message_preview'], 'Persist events atomically.')
        self.assertNotIn('turns', item)

        include_resp = self.client.get('/api/threads?include_turns=true')
        self.assertEqual(include_resp.status_code, 200)
        include_item = include_resp.json()['threads'][0]
        self.assertIn('turns', include_item)
        self.assertEqual(len(include_item['turns']), 2)
        self.assertEqual(include_item['turns'][0]['content'], 'Explain transactional outbox')

        detail_resp = self.client.get(f'/api/threads/{thread.thread_id}')
        self.assertEqual(detail_resp.status_code, 200)
        self.assertIn('turns', detail_resp.json())
        self.assertEqual(len(detail_resp.json()['turns']), 2)

    def test_get_threads_hybrid_search_full_word_stemmed_and_partial_word(self):
        me = self.client.get('/api/auth/me')
        visitor = HubUser.objects.get(visitor_id=me.json()['owner_id'])

        t1 = Thread.objects.create(owner=visitor, agent_id='coding', title='Running Benchmarks')
        Turn.objects.create(thread=t1, role='user', content='PostgreSQL architecture guide')
        t2 = Thread.objects.create(owner=visitor, agent_id='weather', title='Weather Forecast')
        Turn.objects.create(thread=t2, role='assistant', content='Sunny afternoon')
        call_command('rebuild_read_models')

        # Full-word stemmed match via SearchVectorField ('runs' -> 'Running')
        stemmed_resp = self.client.get('/api/threads?q=runs')
        self.assertEqual(stemmed_resp.status_code, 200)
        self.assertEqual([t['id'] for t in stemmed_resp.json()['threads']], [str(t1.thread_id)])

        # Partial-word icontains fallback on search_text ('arch' -> 'architecture')
        partial_turn_resp = self.client.get('/api/threads?q=arch')
        self.assertEqual(partial_turn_resp.status_code, 200)
        self.assertEqual(
            [t['id'] for t in partial_turn_resp.json()['threads']],
            [str(t1.thread_id)],
        )

        # Partial-word icontains fallback on title ('weath' -> 'Weather Forecast')
        partial_title_resp = self.client.get('/api/threads?q=weath')
        self.assertEqual(partial_title_resp.status_code, 200)
        self.assertEqual(
            [t['id'] for t in partial_title_resp.json()['threads']],
            [str(t2.thread_id)],
        )



