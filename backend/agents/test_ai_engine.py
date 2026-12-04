import ast
import subprocess
import sys
from pathlib import Path
from unittest import TestCase

BACKEND_DIR = Path(__file__).resolve().parent.parent
AI_ENGINE_DIR = BACKEND_DIR / 'ai_engine'


def _find_django_imports(py_file: Path) -> list[str]:
    tree = ast.parse(py_file.read_text(encoding='utf-8'), filename=str(py_file))
    violations: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name == 'django' or alias.name.startswith('django.'):
                    violations.append(f'{py_file.name}:{node.lineno}: import {alias.name}')
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ''
            if module == 'django' or module.startswith('django.'):
                violations.append(f'{py_file.name}:{node.lineno}: from {module} import ...')
    return violations


class AiEngineIsolationTests(TestCase):
    def test_ai_engine_package_has_zero_django_imports(self):
        self.assertTrue(AI_ENGINE_DIR.is_dir(), f'Expected package directory at {AI_ENGINE_DIR}')
        py_files = sorted(AI_ENGINE_DIR.rglob('*.py'))
        self.assertGreater(len(py_files), 0, 'ai_engine/ must contain Python modules')

        violations: list[str] = []
        for py_file in py_files:
            violations.extend(_find_django_imports(py_file))
        self.assertEqual(violations, [], f'Found forbidden django imports in ai_engine/: {violations}')

        proc = subprocess.run(
            [
                sys.executable,
                '-c',
                'import sys, ai_engine; assert "django" not in sys.modules, "django leaked into sys.modules"',
            ],
            cwd=str(BACKEND_DIR),
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(
            proc.returncode,
            0,
            f'ai_engine failed standalone import without Django:\nstdout={proc.stdout}\nstderr={proc.stderr}',
        )


class RunContextTests(TestCase):
    def test_run_context_is_immutable_and_excludes_secrets_and_gps_from_metadata_and_repr(self):
        from dataclasses import FrozenInstanceError

        from ai_engine.context import RunContext

        ctx = RunContext(
            run_id='run_123',
            id_correlation='cor_456',
            thread_id='thr_789',
            agent_id='weather',
            model_profile={'id': 'gemini-2.5-flash', 'name': 'Gemini 2.5 Flash', 'tier': 'cloud'},
            visitor_id='vis_abc',
            is_authenticated=True,
            is_guest_sandbox=False,
            toggles={'web_search': True, 'rag': False},
            attachment_ids=('att_1',),
            workspace_access_token='ya29.super-secret-oauth-token',
            raw_location={'latitude': 30.0444, 'longitude': 31.2357},
        )

        with self.assertRaises(FrozenInstanceError):
            ctx.agent_id = 'coding'  # type: ignore[misc]

        with self.assertRaises(TypeError):
            ctx.toggles['web_search'] = False  # type: ignore[index]

        rendered = repr(ctx)
        self.assertNotIn('ya29.super-secret-oauth-token', rendered)
        self.assertNotIn('30.0444', rendered)
        self.assertNotIn('31.2357', rendered)

        trace_meta = ctx.to_trace_metadata()
        self.assertEqual(trace_meta['run_id'], 'run_123')
        self.assertEqual(trace_meta['id_correlation'], 'cor_456')
        self.assertEqual(trace_meta['thread_id'], 'thr_789')
        self.assertEqual(trace_meta['agent_id'], 'weather')
        self.assertNotIn('workspace_access_token', trace_meta)
        self.assertNotIn('raw_location', trace_meta)
        self.assertNotIn('ya29.super-secret-oauth-token', str(trace_meta))
        self.assertNotIn('30.0444', str(trace_meta))

        checkpoint_cfg = ctx.to_checkpoint_config()
        self.assertEqual(checkpoint_cfg['recursion_limit'], 15)
        self.assertEqual(checkpoint_cfg['configurable']['thread_id'], 'thr_789')
        self.assertNotIn('ya29.super-secret-oauth-token', str(checkpoint_cfg))
        self.assertNotIn('30.0444', str(checkpoint_cfg))


class CheckpointStrictMsgpackTests(TestCase):
    def test_build_checkpointer_enforces_strict_msgpack_on_postgres_saver(self):
        import os
        from langgraph.checkpoint.postgres import PostgresSaver
        from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer

        from ai_engine.checkpoint import STRICT_RECURSION_LIMIT, build_checkpointer
        from ai_engine.context import RunContext

        self.assertEqual(STRICT_RECURSION_LIMIT, 15)

        fake_conn = object()
        saver = build_checkpointer(fake_conn)
        self.assertIsInstance(saver, PostgresSaver)
        self.assertEqual(os.environ.get('LANGGRAPH_STRICT_MSGPACK'), 'true')
        self.assertIsInstance(saver.serde, JsonPlusSerializer)
        self.assertIsNone(saver.serde._allowed_msgpack_modules)

        ctx = RunContext(
            run_id='run_1',
            id_correlation='cor_1',
            thread_id='thr_1',
            agent_id='general',
            model_profile={'id': 'gemini-2.5-flash'},
            visitor_id='vis_1',
            workspace_access_token='ya29.secret',
            raw_location={'latitude': 30.0, 'longitude': 31.0},
        )
        with self.assertRaises(TypeError):
            saver.serde.dumps_typed({'ctx': ctx})


class DeterministicSevenAgentRoutingTests(TestCase):
    def test_registry_routes_deterministically_across_all_7_agents_and_isolates_checkpoints(self):
        from langgraph.checkpoint.memory import InMemorySaver

        from ai_engine.checkpoint import STRICT_RECURSION_LIMIT, create_strict_serde
        from ai_engine.context import RunContext
        from ai_engine.registry import AGENT_IDS, AgentRegistry

        expected_agents = ('general', 'weather', 'email', 'sheets', 'food', 'image', 'coding')
        self.assertEqual(AGENT_IDS, expected_agents)

        llm_calls: list[dict[str, object]] = []

        class StubLlm:
            def __init__(self, agent_id: str) -> None:
                self.agent_id = agent_id

            def stream(self, messages):
                llm_calls.append({'agent_id': self.agent_id, 'messages': messages})
                yield type('Chunk', (), {'content': f'reply:{self.agent_id}'})()

        image_calls: list[str] = []

        def fake_image_generator(prompt: str, provider: str | None = None):
            image_calls.append(prompt)
            return {
                'provider': provider or 'google',
                'model': 'imagen-3.0-generate-002',
                'summary': 'Generated image summary.',
                'artifact': {'id': 'img_1', 'kind': 'preview', 'title': 'generated-image.html', 'content': '<div/>'},
            }

        checkpointer = InMemorySaver(serde=create_strict_serde())
        registry = AgentRegistry(checkpointer=checkpointer)

        for idx, agent_id in enumerate(expected_agents):
            thread_id = f'thr_{agent_id}_{idx}'
            ctx = RunContext(
                run_id=f'run_{agent_id}',
                id_correlation=f'cor_{agent_id}',
                thread_id=thread_id,
                agent_id=agent_id,
                model_profile={'id': 'gemini-2.5-flash', 'name': 'Gemini 2.5 Flash', 'provider': 'Google', 'tier': 'cloud'},
                visitor_id='vis_test',
                is_authenticated=True,
                is_guest_sandbox=False,
                toggles={'web_search': False, 'rag': False, 'voice_auto_speak': False},
                workspace_access_token='ya29.ephemeral-secret-token',
                raw_location={'latitude': 30.0444, 'longitude': 31.2357},
            )

            events = list(
                registry.stream_turn(
                    run_context=ctx,
                    message=f'Hello {agent_id}',
                    history=[],
                    model_factory=lambda _profile, aid=agent_id: StubLlm(aid),
                    image_generator=fake_image_generator,
                )
            )
            token_text = ''.join(e['delta'] for e in events if e.get('type') == 'token.delta')
            if agent_id == 'image':
                self.assertEqual(token_text, 'Generated image summary.')
            else:
                self.assertEqual(token_text, f'reply:{agent_id}')

            saved = checkpointer.get_tuple({'configurable': {'thread_id': thread_id}})
            self.assertIsNotNone(saved, f'Expected checkpoint for {agent_id}')
            assert saved is not None
            serialized = repr(saved)
            self.assertNotIn('ya29.ephemeral-secret-token', serialized)
            self.assertNotIn('30.0444', serialized)
            self.assertNotIn('31.2357', serialized)
            self.assertEqual(saved.metadata.get('run_id'), f'run_{agent_id}')
            self.assertEqual(saved.metadata.get('id_correlation'), f'cor_{agent_id}')
            self.assertEqual(saved.metadata.get('agent_id'), agent_id)

        self.assertEqual(len(llm_calls), 6)
        self.assertEqual(len(image_calls), 1)
        self.assertEqual(STRICT_RECURSION_LIMIT, 15)

    def test_registry_rejects_unknown_agent_id(self):
        from ai_engine.context import RunContext
        from ai_engine.registry import AgentRegistry

        registry = AgentRegistry()
        ctx = RunContext(
            run_id='run_x',
            id_correlation='cor_x',
            thread_id='thr_x',
            agent_id='nonexistent',
            model_profile={'id': 'gemini-2.5-flash'},
            visitor_id='vis_x',
        )
        with self.assertRaises(ValueError):
            list(registry.stream_turn(run_context=ctx, message='hi', history=[]))


class RuntimeRegistryCheckpointerTests(TestCase):
    def test_runtime_registry_wires_postgres_saver_with_strict_msgpack_and_falls_back_gracefully(self):
        import os
        from unittest.mock import patch
        from langgraph.checkpoint.postgres import PostgresSaver

        from agents import llm_factory
        from ai_engine.checkpoint import STRICT_RECURSION_LIMIT, create_strict_serde

        fake_saver = PostgresSaver(object(), serde=create_strict_serde())
        with patch.object(llm_factory, 'build_checkpointer_from_url', return_value=fake_saver) as mock_build:
            registry = llm_factory.get_runtime_registry(force_refresh=True)
            mock_build.assert_called_once()
            self.assertIs(registry._checkpointer, fake_saver)
            self.assertEqual(os.environ.get('LANGGRAPH_STRICT_MSGPACK'), 'true')
            self.assertEqual(STRICT_RECURSION_LIMIT, 15)

        with patch.object(llm_factory, 'build_checkpointer_from_url', side_effect=RuntimeError('db offline')):
            fallback_registry = llm_factory.get_runtime_registry(force_refresh=True)
            self.assertIsNone(fallback_registry._checkpointer)

        # Reset cached registry so subsequent tests start clean
        llm_factory.reset_runtime_registry()
