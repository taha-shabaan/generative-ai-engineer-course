from unittest.mock import MagicMock, patch

from django.test import SimpleTestCase, override_settings
from pydantic import ValidationError
from rest_framework.test import APITestCase


class SettingsValidationTests(SimpleTestCase):
    def test_prod_settings_fail_fast_on_missing_or_insecure_values(self):
        from config.settings.schema import ProdBackendSettings

        with self.assertRaises(ValidationError):
            ProdBackendSettings(
                ENV_DJANGO_SECRET_KEY='django-insecure-default',
                ENV_DEBUG=False,
                ENV_ALLOWED_HOSTS='api.example.com',
                ENV_DATABASE_URL='postgresql://user:pass@localhost:5432/app',
                ENV_REDIS_URL='redis://localhost:6379/0',
            )

        with self.assertRaises(ValidationError):
            ProdBackendSettings(
                ENV_DJANGO_SECRET_KEY='x' * 40,
                ENV_DEBUG=True,
                ENV_ALLOWED_HOSTS='api.example.com',
                ENV_DATABASE_URL='postgresql://user:pass@localhost:5432/app',
                ENV_REDIS_URL='redis://localhost:6379/0',
            )

        with self.assertRaises(ValidationError):
            ProdBackendSettings(
                ENV_DJANGO_SECRET_KEY='x' * 40,
                ENV_DEBUG=False,
                ENV_ALLOWED_HOSTS='',
                ENV_DATABASE_URL='postgresql://user:pass@localhost:5432/app',
                ENV_REDIS_URL='redis://localhost:6379/0',
            )

        with self.assertRaises(ValidationError):
            ProdBackendSettings(
                ENV_DJANGO_SECRET_KEY='x' * 40,
                ENV_DEBUG=False,
                ENV_ALLOWED_HOSTS='api.example.com',
                ENV_DATABASE_URL='sqlite:///db.sqlite3',
                ENV_REDIS_URL='redis://localhost:6379/0',
            )

        with self.assertRaises(ValidationError):
            ProdBackendSettings(
                ENV_DJANGO_SECRET_KEY='x' * 40,
                ENV_DEBUG=False,
                ENV_ALLOWED_HOSTS='api.example.com',
                ENV_DATABASE_URL='postgresql://user:pass@localhost:5432/app',
                ENV_REDIS_URL='',
            )

    def test_local_settings_allow_dev_defaults_and_build_pooled_postgres_config(self):
        from config.settings.schema import LocalBackendSettings, build_postgres_database_config

        cfg = LocalBackendSettings(
            ENV_DATABASE_URL='postgresql://postgres:postgres@localhost:5432/aihub_test',
            ENV_DB_SSLMODE='disable',
        )
        self.assertEqual(cfg.ENV_ENVIRONMENT, 'local')
        db_cfg = build_postgres_database_config(cfg, is_test_run=False)
        self.assertEqual(db_cfg['ENGINE'], 'django.db.backends.postgresql')
        self.assertEqual(db_cfg['OPTIONS']['prepare_threshold'], 0)
        self.assertEqual(
            db_cfg['OPTIONS']['pool'],
            {
                'min_size': cfg.ENV_DB_POOL_MIN_SIZE,
                'max_size': cfg.ENV_DB_POOL_MAX_SIZE,
                'timeout': cfg.ENV_DB_POOL_TIMEOUT,
            },
        )

    def test_whitenoise_and_split_settings_configured(self):
        from django.conf import settings

        self.assertIn('whitenoise.middleware.WhiteNoiseMiddleware', settings.MIDDLEWARE)
        sec_idx = settings.MIDDLEWARE.index('django.middleware.security.SecurityMiddleware')
        wn_idx = settings.MIDDLEWARE.index('whitenoise.middleware.WhiteNoiseMiddleware')
        self.assertEqual(wn_idx, sec_idx + 1)
        self.assertTrue(str(settings.STATIC_ROOT).endswith('staticfiles'))

        with patch.dict(
            'os.environ',
            {
                'ENV_DJANGO_SECRET_KEY': 'prod-secret-key-at-least-32-characters-long',
                'ENV_DEBUG': 'false',
                'ENV_ALLOWED_HOSTS': 'api.example.com',
                'ENV_DATABASE_URL': 'postgresql://user:pass@db.example.com:5432/prod',
                'ENV_REDIS_URL': 'rediss://default:pass@redis.example.com:6379/0',
            },
            clear=False,
        ):
            import importlib
            import config.settings.prod as prod_settings

            importlib.reload(prod_settings)
            self.assertFalse(prod_settings.DEBUG)
            self.assertEqual(
                prod_settings.STORAGES['staticfiles']['BACKEND'],
                'whitenoise.storage.CompressedManifestStaticFilesStorage',
            )
            self.assertEqual(prod_settings.DATABASES['default']['OPTIONS']['prepare_threshold'], 0)


class ObservabilitySanitizerTests(SimpleTestCase):
    def test_sanitize_payload_redacts_pii_secrets_oauth_and_gps(self):
        from agents.observability import REDACTED, sanitize_payload

        raw = {
            'password': 'my-password',
            'token': 'tok-123',
            'oauth_access_token': 'ya29.a0AfH6SM...',
            'refresh_token': '1//0g...',
            'secret': 'super-secret',
            'SECRET_GOOGLE_OAUTH_CLIENT_SECRET': 'gocspx-xyz',
            'card_number': '4111111111111111',
            'cvv': '123',
            'ssn': '123-45-6789',
            'dob': '1990-01-01',
            'latitude': 30.0444,
            'longitude': 31.2357,
            'gps': {'lat': 30.0444, 'lng': 31.2357},
            'nested': {
                'authorization': 'Bearer eyJhbGciOiJIUzI1NiJ9.payload.sig',
                'db_url': 'postgresql://admin:s3cr3t@db.example.com:5432/app',
                'safe_note': 'hello world',
            },
        }
        cleaned = sanitize_payload(raw)

        for key in (
            'password',
            'token',
            'oauth_access_token',
            'refresh_token',
            'secret',
            'SECRET_GOOGLE_OAUTH_CLIENT_SECRET',
            'card_number',
            'cvv',
            'ssn',
            'dob',
            'latitude',
            'longitude',
            'gps',
        ):
            self.assertEqual(cleaned[key], REDACTED, f'Expected {key} to be redacted')

        self.assertEqual(cleaned['nested']['authorization'], REDACTED)
        self.assertNotIn('s3cr3t', cleaned['nested']['db_url'])
        self.assertEqual(cleaned['nested']['safe_note'], 'hello world')

    def test_structlog_json_output_includes_correlation_and_run_id_and_redacts(self):
        import io
        import json
        import structlog
        from agents.observability import REDACTED, bind_run_context, clear_run_context, configure_structlog

        buf = io.StringIO()
        configure_structlog(stream=buf, log_level='INFO')
        clear_run_context()
        bind_run_context(id_correlation='cor_obs_123', run_id='run_obs_456')
        try:
            logger = structlog.get_logger('agents.test')
            logger.info(
                'turn.completed',
                password='leak-password',
                lat=30.0444,
                lng=31.2357,
                model='gemini-2.5-flash',
            )
        finally:
            clear_run_context()

        line = buf.getvalue().strip().splitlines()[-1]
        record = json.loads(line)
        self.assertEqual(record['event'], 'turn.completed')
        self.assertEqual(record['id_correlation'], 'cor_obs_123')
        self.assertEqual(record['run_id'], 'run_obs_456')
        self.assertEqual(record['password'], REDACTED)
        self.assertEqual(record['lat'], REDACTED)
        self.assertEqual(record['lng'], REDACTED)
        self.assertEqual(record['model'], 'gemini-2.5-flash')

    def test_sentry_before_send_redacts_secrets_and_attaches_correlation(self):
        from agents.observability import REDACTED, bind_run_context, clear_run_context, sanitize_sentry_event

        clear_run_context()
        bind_run_context(id_correlation='cor_sen_1', run_id='run_sen_2')
        try:
            event = {
                'message': 'Failure for postgresql://postgres:topsecret@db.host:5432/app',
                'extra': {
                    'token': 'ghp_secret123',
                    'cvv': '999',
                    'coordinates': [30.04, 31.23],
                },
                'request': {
                    'headers': {
                        'Authorization': 'Bearer secret-jwt',
                        'X-Correlation-ID': 'cor_sen_1',
                    }
                },
            }
            sanitized = sanitize_sentry_event(event, {})
        finally:
            clear_run_context()

        self.assertEqual(sanitized['tags']['id_correlation'], 'cor_sen_1')
        self.assertEqual(sanitized['tags']['run_id'], 'run_sen_2')
        self.assertNotIn('topsecret', sanitized['message'])
        self.assertEqual(sanitized['extra']['token'], REDACTED)
        self.assertEqual(sanitized['extra']['cvv'], REDACTED)
        self.assertEqual(sanitized['extra']['coordinates'], REDACTED)
        self.assertEqual(sanitized['request']['headers']['Authorization'], REDACTED)
        self.assertEqual(sanitized['request']['headers']['X-Correlation-ID'], 'cor_sen_1')


class HealthEndpointTests(APITestCase):
    @override_settings(REDIS_URL='redis://default:secret@localhost:6379/0')
    @patch('agents.views.redis.from_url')
    def test_health_returns_200_when_postgres_and_redis_are_reachable(self, mock_redis_from_url):
        mock_client = MagicMock()
        mock_client.ping.return_value = True
        mock_redis_from_url.return_value = mock_client

        response = self.client.get('/api/health', HTTP_X_CORRELATION_ID='cor_health_ok')

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['X-Correlation-ID'], 'cor_health_ok')
        data = response.json()
        self.assertEqual(data['status'], 'ok')
        self.assertEqual(data['id_correlation'], 'cor_health_ok')
        self.assertEqual(data['checks']['postgres']['status'], 'ok')
        self.assertEqual(data['checks']['redis']['status'], 'ok')

    @override_settings(REDIS_URL='redis://default:supersecret@redis.internal:6379/0')
    @patch('agents.views.redis.from_url')
    def test_health_returns_503_when_redis_is_unreachable_without_leaking_secret(self, mock_redis_from_url):
        mock_client = MagicMock()
        mock_client.ping.side_effect = ConnectionError(
            'Error connecting to redis://default:supersecret@redis.internal:6379/0'
        )
        mock_redis_from_url.return_value = mock_client

        response = self.client.get('/api/health')

        self.assertEqual(response.status_code, 503)
        data = response.json()
        self.assertEqual(data['status'], 'unhealthy')
        self.assertEqual(data['checks']['postgres']['status'], 'ok')
        self.assertEqual(data['checks']['redis']['status'], 'error')
        self.assertNotIn('supersecret', response.content.decode('utf-8'))

    @override_settings(REDIS_URL='redis://localhost:6379/0')
    @patch('agents.views.connection.cursor')
    @patch('agents.views.redis.from_url')
    def test_health_returns_503_when_postgres_is_unreachable(self, mock_redis_from_url, mock_cursor):
        mock_client = MagicMock()
        mock_client.ping.return_value = True
        mock_redis_from_url.return_value = mock_client
        mock_cursor.side_effect = RuntimeError('postgresql://pg:pgsecret@db:5432/app down')

        response = self.client.get('/api/health')

        self.assertEqual(response.status_code, 503)
        data = response.json()
        self.assertEqual(data['status'], 'unhealthy')
        self.assertEqual(data['checks']['postgres']['status'], 'error')
        self.assertEqual(data['checks']['redis']['status'], 'ok')
        self.assertNotIn('pgsecret', response.content.decode('utf-8'))
