import uuid

from django.contrib import admin
from django.db import IntegrityError, transaction
from django.test import RequestFactory, TestCase, TransactionTestCase

from agents.models import DeadLetterEvent, OutboxEvent, ProcessedEvent


class OutboxModelsAndAdminTests(TestCase):
    def test_outbox_processed_and_dlq_models_enforce_constraints_and_defaults(self):
        event_id = uuid.uuid4()
        outbox = OutboxEvent.objects.create(
            event_id=event_id,
            event_type='agents.thread.created',
            schema_version='1.0.0',
            aggregate_type='thread',
            aggregate_id='thr_123',
            id_correlation='cor_123',
            payload={'thread_id': 'thr_123'},
        )
        self.assertEqual(outbox.status, OutboxEvent.STATUS_PENDING)
        self.assertIsNone(outbox.locked_at)
        self.assertIsNone(outbox.dispatched_at)

        ProcessedEvent.objects.create(event_id=event_id, consumer_name='thread_summary')
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                ProcessedEvent.objects.create(event_id=event_id, consumer_name='thread_summary')

        dlq = DeadLetterEvent.objects.create(
            event_id=event_id,
            consumer_name='s3_cleanup',
            event_type='agents.thread.created',
            id_correlation='cor_123',
            error_class=DeadLetterEvent.ERROR_TRANSIENT,
            error_code='S3_TIMEOUT',
            error_message='Timed out',
            payload_snapshot={'thread_id': 'thr_123'},
        )
        self.assertEqual(dlq.status, DeadLetterEvent.STATUS_OPEN)
        self.assertIsNone(dlq.replayed_at)

    def test_outbox_and_dlq_registered_read_only_in_admin(self):
        request = RequestFactory().get('/admin/')
        for model_cls in (OutboxEvent, DeadLetterEvent):
            self.assertIn(model_cls, admin.site._registry)
            model_admin = admin.site._registry[model_cls]
            self.assertFalse(model_admin.has_add_permission(request))
            self.assertFalse(model_admin.has_change_permission(request))
            self.assertFalse(model_admin.has_delete_permission(request))


class EventRegistryTests(TestCase):
    def test_validates_all_v1_event_types_and_scrubs_sensitive_fields(self):
        from agents.events.registry import validate_and_sanitize_event

        cases = [
            (
                'agents.thread.created',
                'thread',
                'thr_1',
                {
                    'thread_id': 'thr_1',
                    'owner_id': 'usr_1',
                    'agent_id': 'general',
                    'title': 'Bearer sk-secret1234567890abcd',
                    'is_pinned': False,
                    'is_title_custom': False,
                    'last_model_profile_id': 'gemini-2.5-flash',
                    'aggregate_version': 1,
                },
            ),
            (
                'agents.thread.updated',
                'thread',
                'thr_1',
                {
                    'thread_id': 'thr_1',
                    'owner_id': 'usr_1',
                    'title': 'Updated title',
                    'is_pinned': True,
                    'is_title_custom': True,
                    'last_model_profile_id': 'gemini-2.5-flash',
                    'aggregate_version': 2,
                },
            ),
            (
                'agents.thread.deleted',
                'thread',
                'thr_1',
                {
                    'thread_id': 'thr_1',
                    'owner_id': 'usr_1',
                    's3_targets': ['uploads/a.png'],
                    'aggregate_version': 3,
                },
            ),
            (
                'agents.threads.merged',
                'hub_user',
                'usr_target',
                {
                    'source_owner_id': 'usr_guest',
                    'target_owner_id': 'usr_target',
                    'merged_thread_ids': ['thr_1', 'thr_2'],
                    'aggregate_version': 1,
                },
            ),
            (
                'agents.turn.completed',
                'thread',
                'thr_1',
                {
                    'thread_id': 'thr_1',
                    'turn_id': 'trn_1',
                    'owner_id': 'usr_1',
                    'agent_id': 'weather',
                    'role': 'assistant',
                    'content_preview': 'lat=30.0444 lng=31.2357',
                    'turn_count': 2,
                    'model_profile_id': 'gemini-2.5-flash',
                    'aggregate_version': 4,
                },
            ),
            (
                'agents.guest_sandbox.expired',
                'guest_sandbox',
                'batch_1',
                {
                    'expired_owner_ids': ['usr_g1'],
                    'deleted_thread_ids': ['thr_g1'],
                    's3_targets': ['uploads/g1.pdf'],
                },
            ),
        ]

        for event_type, agg_type, agg_id, payload in cases:
            envelope = validate_and_sanitize_event(
                event_type=event_type,
                aggregate_type=agg_type,
                aggregate_id=agg_id,
                id_correlation='cor_test_1',
                payload=payload,
            )
            self.assertEqual(envelope.event_type, event_type)
            self.assertEqual(envelope.schema_version, '1.0.0')
            self.assertEqual(envelope.occurred_at.utcoffset().total_seconds(), 0)

        # Verify sanitization scrubbed secret token and GPS coordinates
        created = validate_and_sanitize_event(
            event_type='agents.thread.created',
            aggregate_type='thread',
            aggregate_id='thr_1',
            id_correlation='cor_test_1',
            payload=cases[0][3],
        )
        self.assertNotIn('sk-secret1234567890abcd', created.payload['title'])
        self.assertIn('[REDACTED]', created.payload['title'])

        turn = validate_and_sanitize_event(
            event_type='agents.turn.completed',
            aggregate_type='thread',
            aggregate_id='thr_1',
            id_correlation='cor_test_1',
            payload=cases[4][3],
        )
        self.assertNotIn('30.0444', turn.payload['content_preview'])
        self.assertIn('[REDACTED]', turn.payload['content_preview'])

    def test_rejects_unregistered_event_type_or_invalid_payload(self):
        from agents.events.registry import EventValidationError, validate_and_sanitize_event

        with self.assertRaises(EventValidationError):
            validate_and_sanitize_event(
                event_type='agents.unknown.happened',
                aggregate_type='thread',
                aggregate_id='thr_1',
                id_correlation='cor_1',
                payload={'foo': 'bar'},
            )

        with self.assertRaises(EventValidationError):
            validate_and_sanitize_event(
                event_type='agents.thread.created',
                aggregate_type='thread',
                aggregate_id='thr_1',
                id_correlation='cor_1',
                payload={'missing_required_fields': True},
            )


class EventBusAndOutboxSweeperTests(TestCase):
    def test_publish_rejects_invalid_event_before_db_write(self):
        from agents.events import EventValidationError, get_event_bus

        bus = get_event_bus()
        with self.assertRaises(EventValidationError):
            bus.publish(
                'agents.unregistered.event',
                aggregate_type='thread',
                aggregate_id='thr_1',
                id_correlation='cor_invalid',
                payload={'foo': 'bar'},
            )
        self.assertEqual(OutboxEvent.objects.count(), 0)

    def test_publish_schedules_on_commit_task_in_production_mode(self):
        from unittest.mock import patch

        from agents.events import get_event_bus

        bus = get_event_bus(eager=False)
        with patch('agents.tasks.dispatch_outbox_event_task.delay') as mock_delay:
            with self.captureOnCommitCallbacks(execute=True):
                outbox = bus.publish(
                    'agents.thread.created',
                    aggregate_type='thread',
                    aggregate_id='thr_oncommit',
                    id_correlation='cor_oncommit',
                    payload={
                        'thread_id': 'thr_oncommit',
                        'owner_id': 'usr_1',
                        'agent_id': 'general',
                        'title': 'Hello',
                    },
                )
            mock_delay.assert_called_once_with(str(outbox.event_id))
        outbox.refresh_from_db()
        self.assertEqual(outbox.status, OutboxEvent.STATUS_PENDING)

    def test_eager_mode_dispatches_to_subscribed_consumers_and_marks_dispatched(self):
        from agents.events import get_event_bus, temporary_consumer, use_eager_event_bus

        received = []

        def _handler(envelope):
            received.append((envelope.event_id, envelope.payload['thread_id']))

        with temporary_consumer('agents.thread.created', 'test_eager_consumer', _handler):
            with use_eager_event_bus():
                outbox = get_event_bus().publish(
                    'agents.thread.created',
                    aggregate_type='thread',
                    aggregate_id='thr_eager',
                    id_correlation='cor_eager',
                    payload={
                        'thread_id': 'thr_eager',
                        'owner_id': 'usr_1',
                        'agent_id': 'general',
                        'title': 'Eager',
                    },
                )

        self.assertEqual(received, [(outbox.event_id, 'thr_eager')])
        outbox.refresh_from_db()
        self.assertEqual(outbox.status, OutboxEvent.STATUS_DISPATCHED)
        self.assertIsNotNone(outbox.dispatched_at)

    def test_claim_outbox_events_recovers_stale_locks_and_prunes_30_day_old_rows(self):
        from datetime import timedelta

        from django.utils import timezone

        from agents.events.bus import claim_outbox_events, prune_dispatched_outbox_events

        now = timezone.now()
        fresh_pending = OutboxEvent.objects.create(
            event_type='agents.thread.created',
            aggregate_type='thread',
            aggregate_id='thr_fresh',
            id_correlation='cor_1',
            payload={'thread_id': 'thr_fresh', 'owner_id': 'u1', 'agent_id': 'general'},
            status=OutboxEvent.STATUS_PENDING,
        )
        active_locked = OutboxEvent.objects.create(
            event_type='agents.thread.created',
            aggregate_type='thread',
            aggregate_id='thr_locked',
            id_correlation='cor_2',
            payload={'thread_id': 'thr_locked', 'owner_id': 'u1', 'agent_id': 'general'},
            status=OutboxEvent.STATUS_PUBLISHING,
            locked_at=now - timedelta(minutes=2),
        )
        stale_locked = OutboxEvent.objects.create(
            event_type='agents.thread.created',
            aggregate_type='thread',
            aggregate_id='thr_stale',
            id_correlation='cor_3',
            payload={'thread_id': 'thr_stale', 'owner_id': 'u1', 'agent_id': 'general'},
            status=OutboxEvent.STATUS_PUBLISHING,
            locked_at=now - timedelta(minutes=6),
        )
        old_dispatched = OutboxEvent.objects.create(
            event_type='agents.thread.created',
            aggregate_type='thread',
            aggregate_id='thr_old',
            id_correlation='cor_4',
            payload={'thread_id': 'thr_old', 'owner_id': 'u1', 'agent_id': 'general'},
            status=OutboxEvent.STATUS_DISPATCHED,
            dispatched_at=now - timedelta(days=31),
        )
        recent_dispatched = OutboxEvent.objects.create(
            event_type='agents.thread.created',
            aggregate_type='thread',
            aggregate_id='thr_recent',
            id_correlation='cor_5',
            payload={'thread_id': 'thr_recent', 'owner_id': 'u1', 'agent_id': 'general'},
            status=OutboxEvent.STATUS_DISPATCHED,
            dispatched_at=now - timedelta(days=5),
        )

        claimed = claim_outbox_events(batch_size=10)
        claimed_ids = {row.event_id for row in claimed}
        self.assertIn(fresh_pending.event_id, claimed_ids)
        self.assertIn(stale_locked.event_id, claimed_ids)
        self.assertNotIn(active_locked.event_id, claimed_ids)
        self.assertNotIn(old_dispatched.event_id, claimed_ids)
        self.assertNotIn(recent_dispatched.event_id, claimed_ids)

        deleted = prune_dispatched_outbox_events(days=30)
        self.assertEqual(deleted, 1)
        self.assertFalse(OutboxEvent.objects.filter(event_id=old_dispatched.event_id).exists())
        self.assertTrue(OutboxEvent.objects.filter(event_id=recent_dispatched.event_id).exists())


class FanOutIdempotencyAndDeadLetterTests(TestCase):
    def test_beat_schedule_registers_15s_outbox_sweeper_and_30d_pruner(self):
        from django.conf import settings

        schedule = settings.CELERY_BEAT_SCHEDULE
        self.assertIn('sweep-outbox-events', schedule)
        self.assertEqual(schedule['sweep-outbox-events']['task'], 'agents.tasks.sweep_outbox_events')
        self.assertEqual(schedule['sweep-outbox-events']['schedule'], 15)
        self.assertIn('prune-outbox-events', schedule)
        self.assertEqual(schedule['prune-outbox-events']['task'], 'agents.tasks.prune_outbox_events')

    def test_fan_out_dispatches_isolated_task_per_consumer_and_enforces_idempotency(self):
        from unittest.mock import patch

        from agents.events import temporary_consumer
        from agents.events.bus import consume_outbox_event
        from agents.tasks import sweep_outbox_events

        calls_a = []
        calls_b = []

        outbox = OutboxEvent.objects.create(
            event_type='agents.thread.deleted',
            aggregate_type='thread',
            aggregate_id='thr_fanout',
            id_correlation='cor_fanout',
            payload={'thread_id': 'thr_fanout', 'owner_id': 'usr_1', 's3_targets': ['a.png']},
        )

        with (
            temporary_consumer('agents.thread.deleted', 'consumer_a', lambda env: calls_a.append(env.event_id)),
            temporary_consumer('agents.thread.deleted', 'consumer_b', lambda env: calls_b.append(env.event_id)),
        ):
            with patch('agents.tasks.consume_outbox_event_task.delay') as mock_delay:
                result = sweep_outbox_events()
            self.assertEqual(result['dispatched'], 1)
            dispatched_consumers = {call.kwargs['consumer_name'] for call in mock_delay.call_args_list}
            self.assertTrue({'consumer_a', 'consumer_b'}.issubset(dispatched_consumers))

            # Deliver consumer_a twice (second must be idempotent no-op) and consumer_b once
            self.assertEqual(consume_outbox_event(event_id=outbox.event_id, consumer_name='consumer_a'), 'processed')
            self.assertEqual(consume_outbox_event(event_id=outbox.event_id, consumer_name='consumer_a'), 'duplicate')
            self.assertEqual(consume_outbox_event(event_id=outbox.event_id, consumer_name='consumer_b'), 'processed')

        self.assertEqual(calls_a, [outbox.event_id])
        self.assertEqual(calls_b, [outbox.event_id])
        self.assertEqual(ProcessedEvent.objects.filter(event_id=outbox.event_id).count(), 2)

    def test_transient_failure_retries_3_times_then_dead_letters_with_error_log_and_sentry(self):
        from unittest.mock import patch

        from agents.events import TransientEventError, temporary_consumer
        from agents.events.bus import consume_outbox_event

        attempts = []

        def _flaky_handler(_envelope):
            attempts.append(1)
            raise TransientEventError('S3 503 Service Unavailable')

        outbox = OutboxEvent.objects.create(
            event_type='agents.thread.deleted',
            aggregate_type='thread',
            aggregate_id='thr_retry',
            id_correlation='cor_retry_123',
            payload={'thread_id': 'thr_retry', 'owner_id': 'usr_1', 's3_targets': ['b.png']},
        )

        from unittest.mock import MagicMock, patch

        with temporary_consumer('agents.thread.deleted', 's3_cleanup', _flaky_handler):
            scope_mock = MagicMock()
            new_scope_cm = MagicMock()
            new_scope_cm.__enter__.return_value = scope_mock
            new_scope_cm.__exit__.return_value = False
            with (
                patch('agents.events.bus._logger.error') as mock_log_error,
                patch('agents.events.bus.sentry_sdk.capture_exception') as mock_sentry,
                patch('agents.events.bus.sentry_sdk.new_scope', return_value=new_scope_cm) as mock_new_scope,
            ):
                status = consume_outbox_event(
                    event_id=outbox.event_id,
                    consumer_name='s3_cleanup',
                    eager=True,
                )

        self.assertEqual(status, 'dead_lettered')
        self.assertEqual(len(attempts), 4)  # initial attempt + 3 retries
        self.assertFalse(
            ProcessedEvent.objects.filter(event_id=outbox.event_id, consumer_name='s3_cleanup').exists()
        )
        dlq = DeadLetterEvent.objects.get(event_id=outbox.event_id, consumer_name='s3_cleanup')
        self.assertEqual(dlq.error_class, DeadLetterEvent.ERROR_TRANSIENT)
        self.assertEqual(dlq.retry_count, 3)
        self.assertEqual(dlq.status, DeadLetterEvent.STATUS_OPEN)
        self.assertEqual(dlq.id_correlation, 'cor_retry_123')
        mock_log_error.assert_called_once()
        log_kwargs = mock_log_error.call_args.kwargs
        self.assertEqual(log_kwargs['id_correlation'], 'cor_retry_123')
        self.assertIn('num_attempt', log_kwargs)
        self.assertIn('num_max_attempts', log_kwargs)
        self.assertIn('num_duration_ms', log_kwargs)
        mock_new_scope.assert_called_once()
        scope_mock.set_tag.assert_called_once_with('id_correlation', 'cor_retry_123')
        mock_sentry.assert_called_once()

    def test_invalid_or_unregistered_event_on_consume_dead_letters_immediately_as_permanent(self):
        from unittest.mock import MagicMock, patch

        from agents.events.bus import consume_outbox_event

        bad_outbox = OutboxEvent.objects.create(
            event_type='agents.unregistered.bad',
            aggregate_type='thread',
            aggregate_id='thr_bad',
            id_correlation='cor_perm_123',
            payload={'foo': 'bar'},
        )

        scope_mock = MagicMock()
        new_scope_cm = MagicMock()
        new_scope_cm.__enter__.return_value = scope_mock
        new_scope_cm.__exit__.return_value = False
        with (
            patch('agents.events.bus._logger.error') as mock_log_error,
            patch('agents.events.bus.sentry_sdk.capture_exception') as mock_sentry,
            patch('agents.events.bus.sentry_sdk.new_scope', return_value=new_scope_cm) as mock_new_scope,
        ):
            status = consume_outbox_event(
                event_id=bad_outbox.event_id,
                consumer_name='s3_cleanup',
                eager=True,
            )

        self.assertEqual(status, 'dead_lettered')
        dlq = DeadLetterEvent.objects.get(event_id=bad_outbox.event_id, consumer_name='s3_cleanup')
        self.assertEqual(dlq.error_class, DeadLetterEvent.ERROR_PERMANENT)
        self.assertEqual(dlq.retry_count, 0)
        self.assertEqual(dlq.id_correlation, 'cor_perm_123')
        mock_log_error.assert_called_once()
        mock_new_scope.assert_called_once()
        scope_mock.set_tag.assert_called_once_with('id_correlation', 'cor_perm_123')
        mock_sentry.assert_called_once()


class ReplayDlqCommandTests(TestCase):
    def test_replay_dlq_targeted_filters_and_marks_replayed(self):
        from io import StringIO
        from unittest.mock import patch

        from django.core.management import call_command
        from django.core.management.base import CommandError

        from agents.events import temporary_consumer, use_eager_event_bus

        ev1 = OutboxEvent.objects.create(
            event_type='agents.thread.deleted',
            aggregate_type='thread',
            aggregate_id='thr_dlq_1',
            id_correlation='cor_dlq_1',
            payload={'thread_id': 'thr_dlq_1', 'owner_id': 'usr_1', 's3_targets': ['1.png']},
            status=OutboxEvent.STATUS_DISPATCHED,
        )
        ev2 = OutboxEvent.objects.create(
            event_type='agents.thread.updated',
            aggregate_type='thread',
            aggregate_id='thr_dlq_2',
            id_correlation='cor_dlq_2',
            payload={'thread_id': 'thr_dlq_2', 'owner_id': 'usr_1', 'title': 'New'},
            status=OutboxEvent.STATUS_DISPATCHED,
        )

        # Healthy consumer already processed ev1
        ProcessedEvent.objects.create(event_id=ev1.event_id, consumer_name='healthy_consumer')
        dlq1 = DeadLetterEvent.objects.create(
            event_id=ev1.event_id,
            consumer_name='s3_cleanup',
            event_type='agents.thread.deleted',
            id_correlation='cor_dlq_1',
            error_class=DeadLetterEvent.ERROR_TRANSIENT,
            status=DeadLetterEvent.STATUS_OPEN,
        )
        dlq2 = DeadLetterEvent.objects.create(
            event_id=ev2.event_id,
            consumer_name='summary_updater',
            event_type='agents.thread.updated',
            id_correlation='cor_dlq_2',
            error_class=DeadLetterEvent.ERROR_TRANSIENT,
            status=DeadLetterEvent.STATUS_OPEN,
        )

        dlq1_sibling = DeadLetterEvent.objects.create(
            event_id=ev1.event_id,
            consumer_name='other_failed_consumer',
            event_type='agents.thread.deleted',
            id_correlation='cor_dlq_1',
            error_class=DeadLetterEvent.ERROR_TRANSIENT,
            status=DeadLetterEvent.STATUS_OPEN,
        )

        with self.assertRaises(CommandError):
            call_command('replay_dlq', '--id', 'not-a-uuid')

        replayed = []
        with (
            use_eager_event_bus(True),
            temporary_consumer('agents.thread.deleted', 'healthy_consumer', lambda env: replayed.append(('healthy', env.event_id))),
            temporary_consumer('agents.thread.deleted', 's3_cleanup', lambda env: replayed.append(('s3_cleanup', env.event_id))),
            temporary_consumer('agents.thread.deleted', 'other_failed_consumer', lambda env: replayed.append(('other_failed', env.event_id))),
            temporary_consumer('agents.thread.updated', 'summary_updater', lambda env: replayed.append(('summary_updater', env.event_id))),
        ):
            # 1. Replay by --id (only dlq1, not dlq1_sibling sharing event_id)
            out = StringIO()
            call_command('replay_dlq', '--id', str(dlq1.id), stdout=out)
            dlq1.refresh_from_db()
            dlq1_sibling.refresh_from_db()
            dlq2.refresh_from_db()
            self.assertEqual(dlq1.status, DeadLetterEvent.STATUS_REPLAYED)
            self.assertIsNotNone(dlq1.replayed_at)
            self.assertEqual(dlq1_sibling.status, DeadLetterEvent.STATUS_OPEN)
            self.assertEqual(dlq2.status, DeadLetterEvent.STATUS_OPEN)
            self.assertEqual(replayed, [('s3_cleanup', ev1.event_id)])

            # 2. Replay remaining open rows via --consumer + --event-type
            out2 = StringIO()
            call_command('replay_dlq', '--consumer', 'summary_updater', '--event-type', 'agents.thread.updated', stdout=out2)
            dlq2.refresh_from_db()
            self.assertEqual(dlq2.status, DeadLetterEvent.STATUS_REPLAYED)
            self.assertIsNotNone(dlq2.replayed_at)
            self.assertEqual(replayed, [('s3_cleanup', ev1.event_id), ('summary_updater', ev2.event_id)])

        # 3. Non-eager mode dispatches to Celery task rather than running inline,
        #    and leaves DLQ status OPEN until consume_outbox_event succeeds.
        with (
            use_eager_event_bus(False),
            patch('agents.tasks.consume_outbox_event_task.delay') as delay_mock,
        ):
            out3 = StringIO()
            call_command('replay_dlq', '--id', str(dlq1_sibling.id), stdout=out3)
            delay_mock.assert_called_once_with(
                event_id=str(ev1.event_id),
                consumer_name='other_failed_consumer',
            )
            dlq1_sibling.refresh_from_db()
            self.assertEqual(dlq1_sibling.status, DeadLetterEvent.STATUS_OPEN)
            self.assertIsNone(dlq1_sibling.replayed_at)
            self.assertIn('Queued 1 DeadLetterEvent row(s) for replay.', out3.getvalue())

        # Once the queued consumer actually runs and succeeds, DLQ row becomes STATUS_REPLAYED
        from agents.events.bus import ConsumeStatus, consume_outbox_event

        with temporary_consumer(
            'agents.thread.deleted',
            'other_failed_consumer',
            lambda env: replayed.append(('other_failed', env.event_id)),
        ):
            status = consume_outbox_event(
                event_id=ev1.event_id,
                consumer_name='other_failed_consumer',
            )
            self.assertEqual(status, ConsumeStatus.PROCESSED)
            dlq1_sibling.refresh_from_db()
            self.assertEqual(dlq1_sibling.status, DeadLetterEvent.STATUS_REPLAYED)
            self.assertIsNotNone(dlq1_sibling.replayed_at)

    def test_dlq_sanitizes_error_message_and_prune_preserves_open_dlq(self):
        from datetime import timedelta
        from unittest.mock import MagicMock, patch

        from django.utils import timezone

        from agents.events import temporary_consumer
        from agents.events.bus import consume_outbox_event, prune_dispatched_outbox_events

        old_time = timezone.now() - timedelta(days=45)
        outbox = OutboxEvent.objects.create(
            event_type='agents.thread.deleted',
            aggregate_type='thread',
            aggregate_id='thr_secret_err',
            id_correlation='cor_secret_err',
            payload={'thread_id': 'thr_secret_err', 'owner_id': 'usr_1', 's3_targets': ['a.png']},
            status=OutboxEvent.STATUS_DISPATCHED,
            dispatched_at=old_time,
        )

        def _failing_handler(_env):
            raise RuntimeError('Failed calling https://user:supersecret@example.com with token=sk-secret123456')

        scope_mock = MagicMock()
        new_scope_cm = MagicMock()
        new_scope_cm.__enter__.return_value = scope_mock
        new_scope_cm.__exit__.return_value = False

        with (
            temporary_consumer('agents.thread.deleted', 'leaky_consumer', _failing_handler),
            patch('agents.events.bus.sentry_sdk.new_scope', return_value=new_scope_cm) as new_scope_mock,
            patch('agents.events.bus.sentry_sdk.capture_exception') as capture_mock,
        ):
            status = consume_outbox_event(event_id=outbox.event_id, consumer_name='leaky_consumer')

        self.assertEqual(status, 'dead_lettered')
        dlq = DeadLetterEvent.objects.get(event_id=outbox.event_id, consumer_name='leaky_consumer')
        self.assertNotIn('supersecret', dlq.error_message)
        self.assertNotIn('sk-secret123456', dlq.error_message)
        new_scope_mock.assert_called_once()
        scope_mock.set_tag.assert_called_once_with('id_correlation', 'cor_secret_err')
        capture_mock.assert_called_once()

        # Open DLQ row prevents 30-day pruning from deleting the OutboxEvent
        deleted = prune_dispatched_outbox_events(days=30)
        self.assertEqual(deleted, 0)
        self.assertTrue(OutboxEvent.objects.filter(event_id=outbox.event_id).exists())

        # Once DLQ is replayed, pruning removes the old OutboxEvent
        dlq.status = DeadLetterEvent.STATUS_REPLAYED
        dlq.save(update_fields=['status'])
        deleted_after = prune_dispatched_outbox_events(days=30)
        self.assertEqual(deleted_after, 1)


class OutboxConcurrencyTests(TransactionTestCase):
    def test_skip_locked_prevents_concurrent_double_claim(self):
        import threading

        from django.db import connections

        from agents.events.bus import claim_outbox_events

        ev = OutboxEvent.objects.create(
            event_type='agents.thread.created',
            aggregate_type='thread',
            aggregate_id='thr_concurrent_1',
            id_correlation='cor_concurrent_1',
            payload={'thread_id': 'thr_concurrent_1', 'owner_id': 'usr_1', 'agent_id': 'general', 'title': 'Hi'},
            status=OutboxEvent.STATUS_PENDING,
        )

        results: list[list] = [[], []]
        barrier = threading.Barrier(2)

        def _worker(idx: int):
            try:
                barrier.wait(timeout=5)
                claimed = claim_outbox_events(event_ids=[ev.event_id], batch_size=10)
                results[idx] = [row.event_id for row in claimed]
            finally:
                connections.close_all()

        t1 = threading.Thread(target=_worker, args=(0,))
        t2 = threading.Thread(target=_worker, args=(1,))
        t1.start()
        t2.start()
        t1.join(timeout=10)
        t2.join(timeout=10)

        all_claimed = results[0] + results[1]
        self.assertEqual(all_claimed, [ev.event_id])
