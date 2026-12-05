"""Local development and test Django settings."""

import sys

from agents.observability import configure_langsmith, configure_structlog, init_sentry

from .base import *  # noqa: F401, F403
from .schema import LocalBackendSettings, apply_common_backend_settings

_cfg = LocalBackendSettings()
_is_test_run = len(sys.argv) > 1 and sys.argv[1] == 'test'

apply_common_backend_settings(
    globals(),
    _cfg,
    base_rest_framework=REST_FRAMEWORK,
    is_test_run=_is_test_run,
)

DEBUG = _cfg.ENV_DEBUG
CELERY_BROKER_URL = REDIS_URL or 'memory://'
CELERY_RESULT_BACKEND = REDIS_URL or 'cache+memory://'
CELERY_TASK_ALWAYS_EAGER = _is_test_run
CELERY_TASK_EAGER_PROPAGATES = _is_test_run

STORAGES = {
    'default': {
        'BACKEND': 'django.core.files.storage.FileSystemStorage',
    },
    'staticfiles': {
        'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage',
    },
}

configure_structlog(log_level=LOG_LEVEL)
init_sentry(dsn=SENTRY_DSN, environment=ENVIRONMENT)
configure_langsmith(
    tracing_enabled=LANGSMITH_TRACING,
    api_key=LANGSMITH_API_KEY,
    project=LANGSMITH_PROJECT,
)
