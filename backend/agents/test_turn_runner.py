from django.test import TestCase

from agents.models import HubUser, Thread, Turn
from agents.turn_runner import TurnRunner, TurnValidationError


def _fake_catalog(local_status: str = 'offline') -> dict:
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
            {
                'id': 'groq/llama-3.3-70b-versatile',
                'name': 'Llama 3.3 70B',
                'provider': 'Groq',
                'tier': 'cloud',
                'available': True,
                'capabilities': {'tools': False, 'vision': False},
            },
        ],
        'local': (
            [
                {
                    'id': 'ollama/qwen2.5:7b',
                    'name': 'qwen2.5:7b',
                    'provider': 'Ollama',
                    'tier': 'local',
                    'available': True,
                    'capabilities': {'tools': True, 'vision': False},
                }
            ]
            if local_status == 'online'
            else []
        ),
        'local_runtime': {'status': local_status, 'engine': 'ollama' if local_status == 'online' else None},
    }


class TurnRunnerTests(TestCase):
    def setUp(self):
        self.hub_user = HubUser.objects.create(
            owner_type=HubUser.OWNER_PUBLIC,
            visitor_id='vis_turn_runner_1',
        )

    def test_prepare_and_stream_turn_creates_thread_persists_turns_and_refines_title(self):
        def fake_streamer(**kwargs):
            yield {'type': 'token.delta', 'delta': 'Hello '}
            yield {'type': 'token.delta', 'delta': 'world!'}

        runner = TurnRunner(
            catalog_provider=_fake_catalog,
            completion_streamer=fake_streamer,
            title_refiner=lambda first_msg, reply: 'Greeting hello world',
        )

        prepared = runner.prepare_turn(
            hub_user=self.hub_user,
            payload={
                'agent_id': 'general',
                'model_id': 'gpt-4o-mini',
                'message': 'Please say hello to the world today',
            },
        )
        events = list(runner.stream_turn(prepared, correlation_id='cor_tr_1'))

        self.assertEqual(events[0]['type'], 'turn.started')
        self.assertEqual(events[1], {'type': 'token.delta', 'delta': 'Hello '})
        self.assertEqual(events[2], {'type': 'token.delta', 'delta': 'world!'})
        self.assertEqual(events[3]['type'], 'turn.completed')
        self.assertEqual(events[3]['refined_title'], 'Greeting hello world')
        self.assertEqual(events[3]['turn']['model_id'], 'gpt-4o-mini')

        thread = Thread.objects.get(thread_id=prepared.thread.thread_id)
        self.assertEqual(thread.title, 'Greeting hello world')
        self.assertEqual(thread.turns.count(), 2)
        self.hub_user.refresh_from_db()
        self.assertEqual(self.hub_user.turns_used_24h, 1)

    def test_prepare_turn_rejects_capability_mismatch_with_fallback(self):
        runner = TurnRunner(catalog_provider=_fake_catalog)

        with self.assertRaises(TurnValidationError) as ctx:
            runner.prepare_turn(
                hub_user=self.hub_user,
                payload={
                    'agent_id': 'weather',
                    'model_id': 'groq/llama-3.3-70b-versatile',
                    'message': 'Forecast for Cairo',
                },
            )

        self.assertEqual(ctx.exception.code, 'CAPABILITY_MISMATCH')
        self.assertEqual(ctx.exception.status, 400)
        self.assertEqual(ctx.exception.suggested_fallback_model_id, 'gpt-4o-mini')
        self.assertEqual(Thread.objects.count(), 0)

    def test_stream_turn_emits_turn_failed_without_persisting_assistant_turn_on_error(self):
        def failing_streamer(**kwargs):
            raise RuntimeError('upstream reset')

        runner = TurnRunner(
            catalog_provider=_fake_catalog,
            completion_streamer=failing_streamer,
        )
        prepared = runner.prepare_turn(
            hub_user=self.hub_user,
            payload={
                'agent_id': 'general',
                'model_id': 'gpt-4o-mini',
                'message': 'Trigger failure',
            },
        )
        events = list(runner.stream_turn(prepared, correlation_id='cor_tr_2'))

        self.assertEqual([e['type'] for e in events], ['turn.started', 'turn.failed'])
        self.assertEqual(events[1]['code'], 'STREAM_EXECUTION_FAILED')
        self.assertEqual(Turn.objects.filter(role=Turn.ROLE_ASSISTANT).count(), 0)

    def test_turn_runner_bridges_immutable_run_context_with_run_id_and_correlation(self):
        from dataclasses import FrozenInstanceError
        from ai_engine.context import RunContext

        captured: dict[str, object] = {}

        def fake_streamer(**kwargs):
            captured.update(kwargs)
            yield {'type': 'token.delta', 'delta': 'Bridged!'}

        runner = TurnRunner(
            catalog_provider=_fake_catalog,
            completion_streamer=fake_streamer,
        )
        prepared = runner.prepare_turn(
            hub_user=self.hub_user,
            payload={
                'agent_id': 'weather',
                'model_id': 'gpt-4o-mini',
                'message': 'Weather in Cairo',
                'location': {'latitude': 30.0444, 'longitude': 31.2357},
            },
            correlation_id='cor_bridge_1',
        )
        events = list(runner.stream_turn(prepared, correlation_id='cor_bridge_1'))

        self.assertEqual(events[0]['type'], 'turn.started')
        self.assertEqual(events[0]['id_correlation'], 'cor_bridge_1')
        self.assertTrue(events[0].get('run_id'))

        run_ctx = captured.get('run_context')
        self.assertIsInstance(run_ctx, RunContext)
        assert isinstance(run_ctx, RunContext)
        self.assertEqual(run_ctx.run_id, events[0]['run_id'])
        self.assertEqual(run_ctx.id_correlation, 'cor_bridge_1')
        self.assertEqual(run_ctx.agent_id, 'weather')
        self.assertEqual(run_ctx.visitor_id, self.hub_user.visitor_id)
        self.assertTrue(run_ctx.is_guest_sandbox)
        self.assertFalse(run_ctx.is_authenticated)
        with self.assertRaises(FrozenInstanceError):
            run_ctx.agent_id = 'coding'  # type: ignore[misc]

    def test_turn_runner_binds_run_id_and_emits_structured_run_events(self):
        import io
        import json
        from agents.observability import clear_run_context, configure_structlog

        buf = io.StringIO()
        configure_structlog(stream=buf, log_level='INFO')
        clear_run_context()

        def fake_streamer(**kwargs):
            yield {'type': 'token.delta', 'delta': 'Telemetry ok'}

        runner = TurnRunner(
            catalog_provider=_fake_catalog,
            completion_streamer=fake_streamer,
        )
        try:
            prepared = runner.prepare_turn(
                hub_user=self.hub_user,
                payload={
                    'agent_id': 'general',
                    'model_id': 'gpt-4o-mini',
                    'message': 'Check telemetry',
                },
                correlation_id='cor_initial',
            )
            list(runner.stream_turn(prepared, correlation_id='cor_override'))

            records = [json.loads(line) for line in buf.getvalue().strip().splitlines() if line.strip()]
            events_by_name = {rec.get('event'): rec for rec in records}
            self.assertIn('run.started', events_by_name)
            self.assertIn('run.completed', events_by_name)
            self.assertEqual(events_by_name['run.started']['run_id'], str(prepared.run_id))
            self.assertEqual(events_by_name['run.started']['id_correlation'], 'cor_override')
            self.assertEqual(events_by_name['run.completed']['run_id'], str(prepared.run_id))
            self.assertEqual(events_by_name['run.completed']['id_correlation'], 'cor_override')

            buf.truncate(0)
            buf.seek(0)

            def failing_streamer(**kwargs):
                raise RuntimeError('boom')

            failing_runner = TurnRunner(
                catalog_provider=_fake_catalog,
                completion_streamer=failing_streamer,
            )
            prepared_fail = failing_runner.prepare_turn(
                hub_user=self.hub_user,
                payload={
                    'agent_id': 'general',
                    'model_id': 'gpt-4o-mini',
                    'message': 'Check failure telemetry',
                },
                correlation_id='cor_fail',
            )
            list(failing_runner.stream_turn(prepared_fail, correlation_id='cor_fail'))
            fail_records = [json.loads(line) for line in buf.getvalue().strip().splitlines() if line.strip()]
            fail_events = {rec.get('event'): rec for rec in fail_records}
            self.assertIn('run.failed', fail_events)
            self.assertEqual(fail_events['run.failed']['run_id'], str(prepared_fail.run_id))
            self.assertEqual(fail_events['run.failed']['id_correlation'], 'cor_fail')
        finally:
            clear_run_context()
