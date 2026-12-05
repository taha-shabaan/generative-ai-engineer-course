"""Local development and test Django settings."""

import sys

from agents.observability import configure_structlog, init_sentry

from .base import *  # noqa: F401, F403
from .schema import LocalBackendSettings, build_postgres_database_config

_cfg = LocalBackendSettings()
_is_test_run = len(sys.argv) > 1 and sys.argv[1] == 'test'

ENVIRONMENT = _cfg.ENV_ENVIRONMENT
SECRET_KEY = _cfg.resolved_secret_key
DEBUG = _cfg.ENV_DEBUG
ALLOWED_HOSTS = _cfg.allowed_hosts_list
CORS_ALLOWED_ORIGINS = _cfg.cors_allowed_origins_list
REDIS_URL = _cfg.ENV_REDIS_URL
CELERY_BROKER_URL = REDIS_URL or 'memory://'
CELERY_RESULT_BACKEND = REDIS_URL or 'cache+memory://'
CELERY_TASK_ALWAYS_EAGER = _is_test_run
CELERY_TASK_EAGER_PROPAGATES = _is_test_run
SENTRY_DSN = _cfg.resolved_sentry_dsn
LOG_LEVEL = _cfg.ENV_LOG_LEVEL

S3_BUCKET = _cfg.ENV_S3_BUCKET.strip()
S3_REGION = _cfg.ENV_S3_REGION.strip()
S3_ENDPOINT_URL = _cfg.ENV_S3_ENDPOINT_URL
S3_ACCESS_KEY_ID = _cfg.resolved_s3_access_key_id
S3_SECRET_ACCESS_KEY = _cfg.resolved_s3_secret_access_key
S3_PRESIGNED_TTL_SECONDS = _cfg.ENV_S3_PRESIGNED_TTL_SECONDS
S3_KEY_PREFIX = _cfg.ENV_S3_KEY_PREFIX.strip('/')

DATABASES = {
    'default': build_postgres_database_config(_cfg, is_test_run=_is_test_run),
}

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
