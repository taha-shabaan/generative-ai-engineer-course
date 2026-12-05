"""Production Django settings with strict startup validation and WhiteNoise manifest storage."""

import sys

from agents.observability import configure_structlog, init_sentry

from .base import *  # noqa: F401, F403
from .schema import ProdBackendSettings, build_postgres_database_config

_cfg = ProdBackendSettings()
_is_test_run = len(sys.argv) > 1 and sys.argv[1] == 'test'

ENVIRONMENT = _cfg.ENV_ENVIRONMENT
SECRET_KEY = _cfg.resolved_secret_key
DEBUG = False
ALLOWED_HOSTS = _cfg.allowed_hosts_list
CORS_ALLOWED_ORIGINS = _cfg.cors_allowed_origins_list
CSRF_TRUSTED_ORIGINS = _cfg.csrf_trusted_origins_list
SESSION_COOKIE_DOMAIN = _cfg.cookie_domain
CSRF_COOKIE_DOMAIN = _cfg.cookie_domain
REDIS_URL = _cfg.ENV_REDIS_URL
CELERY_BROKER_URL = REDIS_URL
CELERY_RESULT_BACKEND = REDIS_URL
SENTRY_DSN = _cfg.resolved_sentry_dsn
LOG_LEVEL = _cfg.ENV_LOG_LEVEL

S3_BUCKET = _cfg.ENV_S3_BUCKET.strip()
S3_REGION = _cfg.ENV_S3_REGION.strip()
S3_ENDPOINT_URL = _cfg.ENV_S3_ENDPOINT_URL
S3_ACCESS_KEY_ID = _cfg.resolved_s3_access_key_id
S3_SECRET_ACCESS_KEY = _cfg.resolved_s3_secret_access_key
S3_PRESIGNED_TTL_SECONDS = _cfg.ENV_S3_PRESIGNED_TTL_SECONDS
S3_KEY_PREFIX = _cfg.ENV_S3_KEY_PREFIX.strip('/')

BUDGET_USER_DAILY_USD = _cfg.ENV_BUDGET_USER_DAILY_USD
BUDGET_USER_MONTHLY_USD = _cfg.ENV_BUDGET_USER_MONTHLY_USD
BUDGET_GLOBAL_DAILY_USD = _cfg.ENV_BUDGET_GLOBAL_DAILY_USD
BUDGET_GLOBAL_MONTHLY_USD = _cfg.ENV_BUDGET_GLOBAL_MONTHLY_USD
BUDGET_ESTIMATED_TURN_USD = _cfg.ENV_BUDGET_ESTIMATED_TURN_USD
FX_API_URL = _cfg.ENV_FX_API_URL
FX_STATIC_RATES = _cfg.fx_static_rates_map
FX_ENABLED_CURRENCIES = _cfg.fx_enabled_currencies_list

REST_FRAMEWORK = {
    **REST_FRAMEWORK,
    'DEFAULT_THROTTLE_RATES': {
        'visitor_burst': _cfg.ENV_THROTTLE_BURST_RATE,
        'visitor_sustained': _cfg.ENV_THROTTLE_SUSTAINED_RATE,
    },
}

DATABASES = {
    'default': build_postgres_database_config(_cfg, is_test_run=_is_test_run),
}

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
