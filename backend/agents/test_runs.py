from datetime import timedelta
from decimal import Decimal
import uuid
from unittest.mock import MagicMock, patch

from django.conf import settings
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APITestCase

from agents.identity import VISITOR_COOKIE_NAME, sign_visitor_id
from agents.models import Attachment, HubUser, RagDocument, Run, Thread, Turn
from agents.tasks import cleanup_expired_guest_sandboxes, prune_stale_langgraph_checkpoints
from agents.turn_runner import TurnRunner


def _fake_catalog() -> dict:
    return {
        'cloud': [
            {
                'id': 'gpt-4o-mini',
                'name': 'GPT-4o mini',
                'provider': 'OpenAI',
                'tier': 'cloud',
                'available': True,
                'capabilities': {'tools': True, 'vision': True},
            },
        ],
        'local': [],
        'local_runtime': {'status': 'offline', 'engine': None},
    }


class RunLedgerTurnRunnerTests(TestCase):
    def setUp(self):
        self.hub_user = HubUser.objects.create(
            owner_type=HubUser.OWNER_PUBLIC,
            visitor_id=f'vis_run_test_{uuid.uuid4().hex[:8]}',
        )

    def test_turn_runner_persists_run_ledger_on_success_and_failure(self):
        def ok_streamer(**kwargs):
            yield {'type': 'token.delta', 'delta': 'Hello '}
            yield {
                'type': 'usage',
                'input_tokens': 12,
                'output_tokens': 8,
                'cost_usd': '0.000042',
            }

        runner = TurnRunner(
            catalog_provider=_fake_catalog,
            completion_streamer=ok_streamer,
        )
        prepared = runner.prepare_turn(
            hub_user=self.hub_user,
            payload={
                'agent_id': 'general',
                'model_id': 'gpt-4o-mini',
                'message': 'Hello world',
            },
            correlation_id='cor_run_ok',
        )

        queued_run = Run.objects.get(run_id=prepared.run_id)
        self.assertEqual(queued_run.status, Run.STATUS_QUEUED)
        self.assertEqual(queued_run.run_kind, Run.KIND_TURN)
        self.assertEqual(queued_run.id_correlation, 'cor_run_ok')
        self.assertEqual(queued_run.owner_id, self.hub_user.id)
        self.assertEqual(queued_run.thread_id, prepared.thread.thread_id)
        self.assertEqual(queued_run.agent_id, 'general')
        self.assertEqual(queued_run.model_id, 'gpt-4o-mini')

        events = list(runner.stream_turn(prepared, correlation_id='cor_run_ok'))
        self.assertEqual(events[-1]['type'], 'turn.completed')

        succeeded_run = Run.objects.get(run_id=prepared.run_id)
        self.assertEqual(succeeded_run.status, Run.STATUS_SUCCEEDED)
        self.assertEqual(succeeded_run.turn_id, prepared.assistant_turn_id)
        self.assertEqual(succeeded_run.input_tokens, 12)
        self.assertEqual(succeeded_run.output_tokens, 8)
        self.assertEqual(succeeded_run.total_tokens, 20)
        self.assertEqual(succeeded_run.cost_usd, Decimal('0.000042'))
        self.assertGreaterEqual(succeeded_run.latency_ms, 1)
        self.assertIsNotNone(succeeded_run.started_at)
        self.assertIsNotNone(succeeded_run.completed_at)
        self.assertEqual(succeeded_run.error_class, '')

        def failing_streamer(**kwargs):
            yield {'type': 'token.delta', 'delta': 'Partial'}
            raise RuntimeError('upstream timeout')

        failing_runner = TurnRunner(
            catalog_provider=_fake_catalog,
            completion_streamer=failing_streamer,
        )
        prepared_fail = failing_runner.prepare_turn(
            hub_user=self.hub_user,
            payload={
                'agent_id': 'general',
                'model_id': 'gpt-4o-mini',
                'message': 'Fail please',
            },
            correlation_id='cor_run_fail',
        )
        fail_events = list(failing_runner.stream_turn(prepared_fail, correlation_id='cor_run_fail'))
        self.assertEqual(fail_events[-1]['type'], 'turn.failed')

        failed_run = Run.objects.get(run_id=prepared_fail.run_id)
        self.assertEqual(failed_run.status, Run.STATUS_FAILED)
        self.assertEqual(failed_run.error_class, Run.ERROR_TRANSIENT)
        self.assertEqual(failed_run.error_code, 'STREAM_EXECUTION_FAILED')
        self.assertIn('upstream timeout', failed_run.error_message)
        self.assertIsNotNone(failed_run.completed_at)


class RunStatusApiTests(APITestCase):
    def setUp(self):
        self.owner = HubUser.objects.create(
            owner_type=HubUser.OWNER_PUBLIC,
            visitor_id=f'vis_owner_{uuid.uuid4().hex[:8]}',
        )
        self.other = HubUser.objects.create(
            owner_type=HubUser.OWNER_PUBLIC,
            visitor_id=f'vis_other_{uuid.uuid4().hex[:8]}',
        )

    def test_get_run_status_returns_scoped_ledger_and_rejects_other_visitor(self):
        run = Run.objects.create(
            id_correlation='cor_api_run_1',
            owner=self.owner,
            agent_id='email',
            run_kind=Run.KIND_BULK_EMAIL,
            status=Run.STATUS_FAILED,
            progress_metadata={'stage': 'delivering', 'percent': 60},
            result_pointers={'sent_count': 2},
            error_class=Run.ERROR_DEGRADED,
            error_code='PARTIAL_DELIVERY',
            error_message='1 recipient bounced',
        )

        self.client.cookies[VISITOR_COOKIE_NAME] = sign_visitor_id(self.owner.visitor_id)
        resp = self.client.get(f'/api/runs/{run.run_id}')
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertEqual(body['run_id'], str(run.run_id))
        self.assertEqual(body['id_correlation'], 'cor_api_run_1')
        self.assertEqual(body['run_kind'], Run.KIND_BULK_EMAIL)
        self.assertEqual(body['status'], Run.STATUS_FAILED)
        self.assertEqual(body['progress'], {'stage': 'delivering', 'percent': 60})
        self.assertEqual(body['result'], {'sent_count': 2})
        self.assertEqual(
            body['error'],
            {
                'code': 'PARTIAL_DELIVERY',
                'message': '1 recipient bounced',
                'error_class': Run.ERROR_DEGRADED,
            },
        )

        self.client.cookies[VISITOR_COOKIE_NAME] = sign_visitor_id(self.other.visitor_id)
        forbidden_resp = self.client.get(f'/api/runs/{run.run_id}')
        self.assertEqual(forbidden_resp.status_code, 404)


class AsyncJobsApiTests(APITestCase):
    def setUp(self):
        self.owner = HubUser.objects.create(
            owner_type=HubUser.OWNER_PUBLIC,
            visitor_id=f'vis_async_{uuid.uuid4().hex[:8]}',
        )
        self.client.cookies[VISITOR_COOKIE_NAME] = sign_visitor_id(self.owner.visitor_id)

    def test_rag_upload_returns_202_and_completes_via_celery_eager_run(self):
        pdf_bytes = b'%PDF-1.4\nQuarterly AI Hub Revenue grew 42 percent in Q4.\n%%EOF\n'
        pdf_file = SimpleUploadedFile('q4_report.pdf', pdf_bytes, content_type='application/pdf')

        upload_resp = self.client.post('/api/rag/upload', {'file': pdf_file}, format='multipart')
        self.assertEqual(upload_resp.status_code, 202)
        payload = upload_resp.json()
        self.assertIn('run_id', payload)
        self.assertEqual(payload['run_kind'], Run.KIND_RAG_INGEST)
        self.assertEqual(payload['poll_url'], f"/api/runs/{payload['run_id']}")
        self.assertIn('document', payload)
        doc_id = payload['document']['id']

        run_resp = self.client.get(payload['poll_url'])
        self.assertEqual(run_resp.status_code, 200)
        run_data = run_resp.json()
        self.assertEqual(run_data['status'], Run.STATUS_SUCCEEDED)
        self.assertEqual(run_data['result']['rag_document_id'], doc_id)
        self.assertEqual(run_data['result']['status'], RagDocument.STATUS_READY)
        self.assertGreaterEqual(run_data['result']['chunks'], 1)
        self.assertTrue(run_data['result']['s3_key'].endswith('q4_report.pdf'))
        self.assertTrue(run_data['result']['url'])

        doc = RagDocument.objects.get(id=doc_id)
        self.assertEqual(doc.status, RagDocument.STATUS_READY)
        self.assertGreaterEqual(len(doc.content_chunks), 1)
        stored_run = Run.objects.get(run_id=payload['run_id'])
        self.assertNotIn('url', stored_run.result_pointers)

    def test_bulk_email_report_validates_payload_returns_202_and_completes_for_guest(self):
        bad_resp = self.client.post(
            '/api/email/bulk-report',
            {'recipients': [], 'subject': '', 'body': ''},
            format='json',
        )
        self.assertEqual(bad_resp.status_code, 400)

        resp = self.client.post(
            '/api/email/bulk-report',
            {
                'recipients': ['alice@example.com', 'bob@example.com'],
                'subject': 'Weekly KPI Report',
                'body': 'Revenue is up 12% WoW.',
            },
            format='json',
        )
        self.assertEqual(resp.status_code, 202)
        payload = resp.json()
        self.assertIn('run_id', payload)
        self.assertEqual(payload['run_kind'], Run.KIND_BULK_EMAIL)
        self.assertEqual(payload['poll_url'], f"/api/runs/{payload['run_id']}")

        run_resp = self.client.get(payload['poll_url'])
        self.assertEqual(run_resp.status_code, 200)
        run_data = run_resp.json()
        self.assertEqual(run_data['status'], Run.STATUS_SUCCEEDED)
        self.assertEqual(run_data['result']['mode'], 'sandbox')
        self.assertTrue(run_data['result']['simulated'])
        self.assertEqual(run_data['result']['sent_count'], 2)
        self.assertEqual(run_data['result']['recipients'], ['alice@example.com', 'bob@example.com'])

    def test_bulk_email_report_delivers_via_gmail_api_when_oauth_connected(self):
        from unittest.mock import patch

        oauth_user = HubUser.objects.create(
            owner_type=HubUser.OWNER_OAUTH,
            oauth_sub='sub_bulk_email_1',
            email='ops@example.com',
            display_name='Ops User',
        )
        run = Run.objects.create(
            id_correlation='cor_bulk_oauth',
            owner=oauth_user,
            agent_id='email',
            run_kind=Run.KIND_BULK_EMAIL,
            status=Run.STATUS_QUEUED,
        )
        sent_calls: list[dict] = []

        def fake_http(method: str, url: str, token: str, body: dict | None = None) -> dict:
            sent_calls.append({'method': method, 'url': url, 'token': token, 'body': body})
            return {'id': 'msg_oauth_1'}

        from agents.tasks import send_bulk_email_report_task

        with (
            patch('agents.tasks.resolve_workspace_access_token', return_value='ya29.bulk-token'),
            patch('agents.tasks.default_workspace_http_request', side_effect=fake_http),
        ):
            result = send_bulk_email_report_task(
                run_id=str(run.run_id),
                recipients=['alice@example.com'],
                subject='Weekly KPI',
                body='All systems green.',
            )

        self.assertEqual(result['mode'], 'oauth')
        self.assertEqual(result['sent_count'], 1)
        self.assertEqual(result['failed_count'], 0)
        self.assertEqual(len(sent_calls), 1)
        self.assertEqual(sent_calls[0]['token'], 'ya29.bulk-token')


class ScheduledMaintenanceTasksTests(TestCase):
    def test_beat_schedule_registers_checkpoint_and_sandbox_cleanup_tasks(self):
        schedule = settings.CELERY_BEAT_SCHEDULE
        self.assertIn('prune-stale-langgraph-checkpoints', schedule)
        self.assertEqual(
            schedule['prune-stale-langgraph-checkpoints']['task'],
            'agents.tasks.prune_stale_langgraph_checkpoints',
        )
        self.assertIn('cleanup-expired-guest-sandboxes', schedule)
        self.assertEqual(
            schedule['cleanup-expired-guest-sandboxes']['task'],
            'agents.tasks.cleanup_expired_guest_sandboxes',
        )

    def test_cleanup_expired_guest_sandboxes_deletes_expired_guests_and_s3_objects(self):
        expired_guest = HubUser.objects.create(
            owner_type=HubUser.OWNER_PUBLIC,
            visitor_id=f'vis_expired_{uuid.uuid4().hex[:8]}',
        )
        HubUser.objects.filter(id=expired_guest.id).update(
            last_active_at=timezone.now() - timedelta(days=20),
        )
        active_guest = HubUser.objects.create(
            owner_type=HubUser.OWNER_PUBLIC,
            visitor_id=f'vis_active_{uuid.uuid4().hex[:8]}',
        )
        oauth_user = HubUser.objects.create(
            owner_type=HubUser.OWNER_OAUTH,
            oauth_sub=f'sub_old_{uuid.uuid4().hex[:8]}',
        )
        HubUser.objects.filter(id=oauth_user.id).update(
            last_active_at=timezone.now() - timedelta(days=30),
        )

        expired_thread = Thread.objects.create(owner=expired_guest, agent_id='image', title='Old')
        Turn.objects.create(
            thread=expired_thread,
            role=Turn.ROLE_ASSISTANT,
            content='Generated image',
            artifacts=[{'id': 'art_1', 'kind': 'preview', 's3_uri': 's3://bucket/generated/a.png'}],
        )
        Attachment.objects.create(
            id=f'att_{uuid.uuid4().hex[:10]}',
            owner=expired_guest,
            thread=expired_thread,
            kind=Attachment.KIND_IMAGE,
            filename='meal.png',
            mime_type='image/png',
            size_bytes=123,
            s3_uri='s3://bucket/uploads/meal.png',
        )
        RagDocument.objects.create(
            owner=expired_guest,
            thread=expired_thread,
            name='old.pdf',
            s3_uri='s3://bucket/rag/old.pdf',
        )

        mock_storage = MagicMock()
        mock_storage.delete_objects.return_value = 3
        from agents.events.bus import use_eager_event_bus

        with (
            use_eager_event_bus(True),
            self.captureOnCommitCallbacks(execute=True),
            patch('agents.storage.get_media_storage', return_value=mock_storage),
        ):
            summary = cleanup_expired_guest_sandboxes(ttl_days=14)

        self.assertEqual(summary['deleted_users'], 1)
        self.assertEqual(summary['deleted_threads'], 1)
        self.assertEqual(summary['queued_s3_objects'], 3)
        self.assertFalse(HubUser.objects.filter(id=expired_guest.id).exists())
        self.assertTrue(HubUser.objects.filter(id=active_guest.id).exists())
        self.assertTrue(HubUser.objects.filter(id=oauth_user.id).exists())
        deleted_uris = set(mock_storage.delete_objects.call_args[0][0])
        self.assertEqual(
            deleted_uris,
            {
                's3://bucket/uploads/meal.png',
                's3://bucket/rag/old.pdf',
                's3://bucket/generated/a.png',
            },
        )

    def test_prune_stale_langgraph_checkpoints_runs_safely(self):
        result = prune_stale_langgraph_checkpoints(retention_days=30)
        self.assertIn('stale_threads', result)
        self.assertIn('deleted_rows', result)

