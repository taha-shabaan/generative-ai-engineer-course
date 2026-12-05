"""Production Django settings with strict startup validation and WhiteNoise manifest storage."""

import sys

from agents.observability import configure_langsmith, configure_structlog, init_sentry

from .base import *  # noqa: F401, F403
from .schema import ProdBackendSettings, apply_common_backend_settings

_cfg = ProdBackendSettings()
_is_test_run = len(sys.argv) > 1 and sys.argv[1] == 'test'

apply_common_backend_settings(
    globals(),
    _cfg,
    base_rest_framework=REST_FRAMEWORK,
    is_test_run=_is_test_run,
)

DEBUG = False
CELERY_BROKER_URL = REDIS_URL
CELERY_RESULT_BACKEND = REDIS_URL

STORAGES = {
    'default': {
        'BACKEND': 'django.core.files.storage.FileSystemStorage',
    },
    'staticfiles': {
        'BACKEND': 'whitenoise.storage.CompressedManifestStaticFilesStorage',
    },
}

SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True

configure_structlog(log_level=LOG_LEVEL)
init_sentry(dsn=SENTRY_DSN, environment=ENVIRONMENT)
configure_langsmith(
    tracing_enabled=LANGSMITH_TRACING,
    api_key=LANGSMITH_API_KEY,
    project=LANGSMITH_PROJECT,
)
