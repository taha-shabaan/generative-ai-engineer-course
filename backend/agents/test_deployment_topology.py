"""Offline unit & contract tests for production topology, pre-deploy, proxy auth, and evals."""

from io import StringIO
from pathlib import Path
from unittest.mock import MagicMock, patch

from django.core.management import call_command
from django.test import SimpleTestCase


class PreDeployManagementCommandTests(SimpleTestCase):
    def test_setup_agent_checkpoints_calls_build_checkpointer_from_url_and_closes_pool(self):
        mock_saver = MagicMock()
        mock_conn = MagicMock()
        mock_saver.conn = mock_conn

        with patch(
            'agents.management.commands.setup_agent_checkpoints.build_checkpointer_from_url',
            return_value=mock_saver,
        ) as mock_build:
            out = StringIO()
            call_command('setup_agent_checkpoints', stdout=out)

        mock_build.assert_called_once()
        conn_arg = mock_build.call_args.args[0]
        self.assertTrue(conn_arg.startswith('postgresql://'))
        self.assertEqual(mock_build.call_args.kwargs.get('setup'), True)
        mock_conn.close.assert_called_once()
        self.assertIn('LangGraph checkpoints ready', out.getvalue())

    def test_pre_deploy_runs_migrate_noinput_then_setup_agent_checkpoints(self):
        calls: list[tuple[str, tuple, dict]] = []

        def fake_call_command(name, *args, **kwargs):
            calls.append((name, args, kwargs))

        with patch(
            'agents.management.commands.pre_deploy.call_command',
            side_effect=fake_call_command,
        ):
            out = StringIO()
            call_command('pre_deploy', stdout=out)

        self.assertEqual(len(calls), 2)
        self.assertEqual(calls[0][0], 'migrate')
        self.assertEqual(calls[0][2].get('interactive'), False)
        self.assertEqual(calls[1][0], 'setup_agent_checkpoints')
        self.assertIn('Pre-deploy completed', out.getvalue())


class ContainerTopologyTests(SimpleTestCase):
    @property
    def repo_root(self) -> Path:
        return Path(__file__).resolve().parent.parent.parent

    def test_requirements_includes_gunicorn_and_uvicorn(self):
        reqs = (self.repo_root / 'backend' / 'requirements.txt').read_text(encoding='utf-8')
        lines = {line.strip().lower() for line in reqs.splitlines() if line.strip() and not line.strip().startswith('#')}
        self.assertIn('gunicorn', lines)
        self.assertIn('uvicorn', lines)
        self.assertIn('uvicorn-worker', lines)

    def test_dockerfile_wires_asgi_gunicorn_and_healthcheck(self):
        dockerfile = (self.repo_root / 'backend' / 'Dockerfile').read_text(encoding='utf-8')
        self.assertIn('config.settings.prod', dockerfile)
        self.assertIn('collectstatic --noinput', dockerfile)
        self.assertIn('EXPOSE 8000', dockerfile)
        self.assertIn('/api/health', dockerfile)
        self.assertIn('config.asgi:application', dockerfile)
        self.assertIn('uvicorn_worker.UvicornWorker', dockerfile)

    def test_compose_wires_web_worker_beat_redis_and_pre_deploy(self):
        compose = (self.repo_root / 'docker-compose.yml').read_text(encoding='utf-8')
        for service in ('redis:', 'pre-deploy:', 'web:', 'worker:', 'beat:'):
            self.assertIn(service, compose)
        self.assertIn('"manage.py", "pre_deploy"', compose)
        self.assertIn('"gunicorn", "config.asgi:application", "-k", "uvicorn_worker.UvicornWorker"', compose)
        self.assertIn('"celery", "-A", "config", "worker"', compose)
        self.assertIn('"celery", "-A", "config", "beat"', compose)
        self.assertIn('/api/health', compose)


class ProxyAuthAndCookieContractTests(SimpleTestCase):
    @property
    def repo_root(self) -> Path:
        return Path(__file__).resolve().parent.parent.parent

    def test_vercel_json_rewrites_api_before_spa_fallback(self):
        import json

        vercel_cfg = json.loads(
            (self.repo_root / 'frontend' / 'vercel.json').read_text(encoding='utf-8')
        )
        rewrites = vercel_cfg.get('rewrites', [])
        sources = [rule.get('source') for rule in rewrites]
        self.assertIn('/api/(.*)', sources)
        self.assertIn('/(.*)', sources)
        api_idx = sources.index('/api/(.*)')
        spa_idx = sources.index('/(.*)')
        self.assertLess(api_idx, spa_idx)
        self.assertTrue(rewrites[api_idx]['destination'].endswith('/api/$1'))
        self.assertEqual(rewrites[spa_idx]['destination'], '/index.html')

    def test_settings_preserve_samesite_lax_cors_credentials_and_cookie_domain(self):
        import importlib
        from django.conf import settings as django_settings

        self.assertTrue(django_settings.CORS_ALLOW_CREDENTIALS)
        self.assertEqual(django_settings.SESSION_COOKIE_SAMESITE, 'Lax')
        self.assertEqual(django_settings.CSRF_COOKIE_SAMESITE, 'Lax')

        with patch.dict(
            'os.environ',
            {
                'ENV_DJANGO_SECRET_KEY': 'prod-secret-key-at-least-32-characters-long',
                'ENV_DEBUG': 'false',
                'ENV_ALLOWED_HOSTS': 'api.example.com',
                'ENV_CORS_ALLOWED_ORIGINS': 'https://app.example.com,https://hub.vercel.app',
                'ENV_COOKIE_DOMAIN': '.example.com',
                'ENV_DATABASE_URL': 'postgresql://user:pass@db.example.com:5432/prod',
                'ENV_REDIS_URL': 'rediss://default:pass@redis.example.com:6379/0',
            },
            clear=False,
        ):
            import config.settings.prod as prod_settings

            importlib.reload(prod_settings)
            self.assertTrue(prod_settings.SESSION_COOKIE_SECURE)
            self.assertTrue(prod_settings.CSRF_COOKIE_SECURE)
            self.assertEqual(prod_settings.SESSION_COOKIE_DOMAIN, '.example.com')
            self.assertEqual(prod_settings.CSRF_COOKIE_DOMAIN, '.example.com')
            self.assertEqual(
                prod_settings.CSRF_TRUSTED_ORIGINS,
                ['https://app.example.com', 'https://hub.vercel.app'],
            )

    def test_identity_cookies_preserve_samesite_lax_and_shared_domain(self):
        from django.http import HttpResponse
        from django.test import override_settings

        from agents.identity import (
            OAUTH_SESSION_COOKIE_NAME,
            VISITOR_COOKIE_NAME,
            attach_oauth_session_cookie,
            attach_visitor_cookie,
        )

        response = HttpResponse()
        with override_settings(DEBUG=False, SESSION_COOKIE_DOMAIN='.example.com'):
            attach_visitor_cookie(response, 'signed-visitor')
            attach_oauth_session_cookie(response, 'signed-oauth')

        for name in (VISITOR_COOKIE_NAME, OAUTH_SESSION_COOKIE_NAME):
            cookie = response.cookies[name]
            self.assertEqual(cookie['samesite'], 'Lax')
            self.assertTrue(cookie['httponly'])
            self.assertTrue(cookie['secure'])
            self.assertEqual(cookie['domain'], '.example.com')


class EvalsHarnessTests(SimpleTestCase):
    @property
    def backend_root(self) -> Path:
        return Path(__file__).resolve().parent.parent

    def test_evals_package_is_isolated_from_django(self):
        evals_dir = self.backend_root / 'evals'
        py_files = list(evals_dir.glob('*.py'))
        self.assertTrue(py_files, 'backend/evals/*.py must exist')
        for py_file in py_files:
            content = py_file.read_text(encoding='utf-8')
            self.assertNotIn('import django', content, f'{py_file.name} must not import django')
            self.assertNotIn('from django', content, f'{py_file.name} must not import django')

    def test_evals_dry_run_is_deterministic_and_offline(self):
        from evals.runner import run_evals

        mock_factory = MagicMock(side_effect=AssertionError('dry_run must not instantiate live LLM'))
        results = run_evals(dry_run=True, model_factory=mock_factory)
        self.assertGreaterEqual(len(results), 2)
        self.assertTrue(all(r.passed and r.dry_run and r.latency_ms >= 0 for r in results))
        mock_factory.assert_not_called()

    def test_evals_mocked_provider_evaluates_quality_and_latency(self):
        from evals.runner import EvalCase, run_evals

        fake_model = MagicMock()
        fake_model.invoke.return_value = MagicMock(content='HTTP 200 OK with Python def hello(): pass')

        cases = [
            EvalCase(
                name='passing_case',
                agent_id='coding',
                prompt='Write hello',
                expected_substrings=('def hello',),
                max_latency_ms=5000.0,
            ),
            EvalCase(
                name='failing_case',
                agent_id='general',
                prompt='Say banana',
                expected_substrings=('banana',),
                max_latency_ms=5000.0,
            ),
        ]
        results = run_evals(
            cases=cases,
            model_profile={'id': 'gemini-2.5-flash', 'provider': 'Google', 'tier': 'cloud'},
            dry_run=False,
            model_factory=lambda _profile: fake_model,
        )
        self.assertTrue(results[0].passed)
        self.assertEqual(results[0].missing_substrings, ())
        self.assertFalse(results[1].passed)
        self.assertEqual(results[1].missing_substrings, ('banana',))

    def test_evals_cli_dry_run_json_returns_zero(self):
        import contextlib
        import json
        from evals.runner import main

        buf = StringIO()
        with contextlib.redirect_stdout(buf):
            exit_code = main(['--dry-run', '--json'])
        self.assertEqual(exit_code, 0)
        payload = json.loads(buf.getvalue())
        self.assertEqual(payload['mode'], 'dry_run')
        self.assertTrue(payload['all_passed'])
        self.assertGreaterEqual(len(payload['results']), 2)
