from __future__ import annotations

import json
import logging
import os
from typing import Literal
from urllib.parse import unquote, urlparse

from django.core.exceptions import ImproperlyConfigured
from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_INSECURE_SECRET_PREFIXES = ('django-insecure-', 'replace-with-')


def _resolve_secret(secret_val: str, env_val: str) -> str:
    """Prefer SECRET_* over ENV_* fallback and normalize surrounding whitespace."""
    return (secret_val or env_val).strip()


class BaseBackendSettings(BaseSettings):
    """Validated runtime settings following ENV_{DOMAIN}_{KEY} / SECRET_{DOMAIN}_{KEY} conventions."""

    model_config = SettingsConfigDict(extra='ignore', case_sensitive=True)

    ENV_ENVIRONMENT: Literal['local', 'production'] = 'local'
    ENV_DJANGO_SECRET_KEY: str = (
        'django-insecure-$fs@fvq=3joet=3-1rm(*h-bzoi0tm4w3gwe1m!51!kq+=5#sr'
    )
    SECRET_DJANGO_KEY: str = ''
    ENV_DEBUG: bool = True
    ENV_ALLOWED_HOSTS: str = 'localhost,127.0.0.1,testserver'
    ENV_CORS_ALLOWED_ORIGINS: str = (
        'http://localhost:5173,http://127.0.0.1:5173,'
        'http://localhost:5174,http://127.0.0.1:5174'
    )
    ENV_CSRF_TRUSTED_ORIGINS: str = ''
    ENV_COOKIE_DOMAIN: str = ''

    ENV_DATABASE_URL: str = ''
    ENV_TEST_DATABASE_URL: str = ''
    ENV_DB_CONN_MAX_AGE: int = Field(default=0, ge=0)
    ENV_DB_SSLMODE: str | None = None
    ENV_DB_POOL_ENABLED: bool = True
    ENV_DB_POOL_MIN_SIZE: int = Field(default=1, ge=1)
    ENV_DB_POOL_MAX_SIZE: int = Field(default=10, ge=1)
    ENV_DB_POOL_TIMEOUT: float = Field(default=30.0, gt=0)

    ENV_REDIS_URL: str = ''
    ENV_SENTRY_DSN: str = ''
    SECRET_SENTRY_DSN: str = ''
    ENV_LOG_LEVEL: str = 'INFO'
    ENV_LANGSMITH_TRACING: bool = False
    ENV_LANGSMITH_PROJECT: str = 'ai-hub'
    ENV_LANGSMITH_API_KEY: str = ''
    SECRET_LANGSMITH_API_KEY: str = ''

    ENV_S3_BUCKET: str = ''
    ENV_S3_REGION: str = 'us-east-1'
    ENV_S3_ENDPOINT_URL: str = ''
    ENV_S3_ACCESS_KEY_ID: str = ''
    SECRET_S3_ACCESS_KEY_ID: str = ''
    ENV_S3_SECRET_ACCESS_KEY: str = ''
    SECRET_S3_SECRET_ACCESS_KEY: str = ''
    ENV_S3_PRESIGNED_TTL_SECONDS: int = Field(default=900, ge=60, le=604800)
    ENV_S3_KEY_PREFIX: str = 'hub'

    ENV_WORKSPACE_ENCRYPTION_KEY: str = ''
    SECRET_WORKSPACE_ENCRYPTION_KEY: str = ''
    ENV_GOOGLE_WORKSPACE_CLIENT_ID: str = ''
    ENV_GOOGLE_WORKSPACE_CLIENT_SECRET: str = ''
    SECRET_GOOGLE_WORKSPACE_CLIENT_SECRET: str = ''
    ENV_GOOGLE_WORKSPACE_REDIRECT_URI: str = ''

    ENV_THROTTLE_BURST_RATE: str = '30/min'
    ENV_THROTTLE_SUSTAINED_RATE: str = '300/hour'

    ENV_BUDGET_USER_DAILY_USD: float = Field(default=5.0, ge=0.0)
    ENV_BUDGET_USER_MONTHLY_USD: float = Field(default=50.0, ge=0.0)
    ENV_BUDGET_GLOBAL_DAILY_USD: float = Field(default=100.0, ge=0.0)
    ENV_BUDGET_GLOBAL_MONTHLY_USD: float = Field(default=1000.0, ge=0.0)
    ENV_BUDGET_ESTIMATED_TURN_USD: float = Field(default=0.001, ge=0.0)

    ENV_FX_API_URL: str = 'https://open.er-api.com/v6/latest/USD'
    ENV_FX_STATIC_RATES_JSON: str = '{"USD": 1.0, "EGP": 50.0}'
    ENV_FX_ENABLED_CURRENCIES: str = 'USD,EGP'

    @field_validator('ENV_S3_ENDPOINT_URL')
    @classmethod
    def _validate_s3_endpoint_url(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            return ''
        parsed = urlparse(cleaned)
        if parsed.scheme not in ('http', 'https') or not parsed.netloc:
            raise ValueError('ENV_S3_ENDPOINT_URL must be an http:// or https:// URL')
        return cleaned

    @model_validator(mode='after')
    def _validate_pool_bounds(self) -> 'BaseBackendSettings':
        if self.ENV_DB_POOL_MAX_SIZE < self.ENV_DB_POOL_MIN_SIZE:
            raise ValueError('ENV_DB_POOL_MAX_SIZE must be >= ENV_DB_POOL_MIN_SIZE')
        return self

    @property
    def resolved_secret_key(self) -> str:
        return _resolve_secret(self.SECRET_DJANGO_KEY, self.ENV_DJANGO_SECRET_KEY)

    @property
    def resolved_sentry_dsn(self) -> str:
        return _resolve_secret(self.SECRET_SENTRY_DSN, self.ENV_SENTRY_DSN)

    @property
    def resolved_langsmith_api_key(self) -> str:
        return _resolve_secret(self.SECRET_LANGSMITH_API_KEY, self.ENV_LANGSMITH_API_KEY)

    @property
    def resolved_s3_access_key_id(self) -> str:
        return _resolve_secret(self.SECRET_S3_ACCESS_KEY_ID, self.ENV_S3_ACCESS_KEY_ID)

    @property
    def resolved_s3_secret_access_key(self) -> str:
        return _resolve_secret(self.SECRET_S3_SECRET_ACCESS_KEY, self.ENV_S3_SECRET_ACCESS_KEY)

    @property
    def s3_is_configured(self) -> bool:
        return bool(self.ENV_S3_BUCKET.strip())

    @property
    def resolved_workspace_encryption_key(self) -> str:
        return _resolve_secret(
            self.SECRET_WORKSPACE_ENCRYPTION_KEY,
            self.ENV_WORKSPACE_ENCRYPTION_KEY,
        )

    @property
    def resolved_google_workspace_client_secret(self) -> str:
        return _resolve_secret(
            self.SECRET_GOOGLE_WORKSPACE_CLIENT_SECRET,
            self.ENV_GOOGLE_WORKSPACE_CLIENT_SECRET,
        )

    @property
    def allowed_hosts_list(self) -> list[str]:
        return [h.strip() for h in self.ENV_ALLOWED_HOSTS.split(',') if h.strip()]

    @property
    def cors_allowed_origins_list(self) -> list[str]:
        return [o.strip() for o in self.ENV_CORS_ALLOWED_ORIGINS.split(',') if o.strip()]

    @property
    def csrf_trusted_origins_list(self) -> list[str]:
        if self.ENV_CSRF_TRUSTED_ORIGINS.strip():
            return [o.strip() for o in self.ENV_CSRF_TRUSTED_ORIGINS.split(',') if o.strip()]
        return self.cors_allowed_origins_list

    @property
    def cookie_domain(self) -> str | None:
        return self.ENV_COOKIE_DOMAIN.strip() or None

    @property
    def fx_enabled_currencies_list(self) -> list[str]:
        currencies = [
            c.strip().upper()
            for c in self.ENV_FX_ENABLED_CURRENCIES.split(',')
            if c.strip()
        ]
        if 'USD' not in currencies:
            currencies.insert(0, 'USD')
        return currencies

    @property
    def fx_static_rates_map(self) -> dict[str, float]:
        rates: dict[str, float] = {'USD': 1.0, 'EGP': 50.0}
        raw = self.ENV_FX_STATIC_RATES_JSON.strip()
        if raw:
            try:
                parsed = json.loads(raw)
                if isinstance(parsed, dict):
                    for key, val in parsed.items():
                        try:
                            numeric = float(val)
                            if numeric > 0:
                                rates[str(key).strip().upper()] = numeric
                        except (TypeError, ValueError):
                            continue
            except ValueError as exc:
                logging.getLogger(__name__).warning(
                    'fx.static_rates_json_invalid: %s',
                    exc,
                )
        rates['USD'] = 1.0
        return rates


class LocalBackendSettings(BaseBackendSettings):
    """Settings schema for local development and automated test runs."""

    ENV_ENVIRONMENT: Literal['local'] = 'local'
    ENV_DEBUG: bool = True


class ProdBackendSettings(BaseBackendSettings):
    """Strict production settings schema that fails fast on missing or insecure config."""

    ENV_ENVIRONMENT: Literal['production'] = 'production'
    ENV_DEBUG: bool = False

    @field_validator('ENV_DEBUG')
    @classmethod
    def _reject_debug_in_prod(cls, value: bool) -> bool:
        if value:
            raise ValueError('ENV_DEBUG must be false in production')
        return value

    @model_validator(mode='after')
    def _validate_production_requirements(self) -> 'ProdBackendSettings':
        secret = self.resolved_secret_key
        if (
            not secret
            or len(secret) < 32
            or any(secret.startswith(prefix) for prefix in _INSECURE_SECRET_PREFIXES)
        ):
            raise ValueError(
                'ENV_DJANGO_SECRET_KEY (or SECRET_DJANGO_KEY) must be a strong secret >= 32 chars in production'
            )

        hosts = self.allowed_hosts_list
        if not hosts or '*' in hosts:
            raise ValueError(
                'ENV_ALLOWED_HOSTS must list explicit hostnames (not empty or "*") in production'
            )

        db_parsed = urlparse(self.ENV_DATABASE_URL.strip())
        if db_parsed.scheme not in ('postgres', 'postgresql'):
            raise ValueError(
                'ENV_DATABASE_URL must be a valid postgresql:// URL in production'
            )

        redis_parsed = urlparse(self.ENV_REDIS_URL.strip())
        if redis_parsed.scheme not in ('redis', 'rediss'):
            raise ValueError(
                'ENV_REDIS_URL must be a valid redis:// or rediss:// URL in production'
            )

        return self


def build_postgres_database_config(
    cfg: BaseBackendSettings,
    *,
    is_test_run: bool = False,
) -> dict[str, object]:
    """Build Django PostgreSQL DATABASES['default'] with psycopg 3 pooling and prepare_threshold=0."""
    raw_url = (
        (cfg.ENV_TEST_DATABASE_URL if is_test_run else '')
        or cfg.ENV_DATABASE_URL
        or os.environ.get('DATABASE_URL', '')
        or os.environ.get('SUPABASE_DB_URL', '')
    ).strip()
    if not raw_url:
        raise ImproperlyConfigured(
            'ENV_DATABASE_URL is required; SQLite is prohibited by ADR-0002.'
        )

    parsed = urlparse(raw_url)
    if parsed.scheme not in ('postgres', 'postgresql'):
        raise ImproperlyConfigured(
            f'Unsupported database scheme "{parsed.scheme}"; PostgreSQL is required.'
        )

    default_sslmode = (
        'prefer' if (is_test_run and cfg.ENV_TEST_DATABASE_URL) else 'require'
    )
    options: dict[str, object] = {
        'sslmode': cfg.ENV_DB_SSLMODE or default_sslmode,
        'prepare_threshold': 0,
    }
    if cfg.ENV_DB_POOL_ENABLED and not is_test_run:
        options['pool'] = {
            'min_size': cfg.ENV_DB_POOL_MIN_SIZE,
            'max_size': cfg.ENV_DB_POOL_MAX_SIZE,
            'timeout': cfg.ENV_DB_POOL_TIMEOUT,
        }

    return {
        'ENGINE': 'django.db.backends.postgresql',
        'NAME': unquote(parsed.path.lstrip('/')) or 'postgres',
        'USER': unquote(parsed.username or ''),
        'PASSWORD': unquote(parsed.password or ''),
        'HOST': parsed.hostname or 'localhost',
        'PORT': str(parsed.port or 5432),
        'CONN_MAX_AGE': cfg.ENV_DB_CONN_MAX_AGE,
        'OPTIONS': options,
    }


def apply_common_backend_settings(
    namespace: dict[str, object],
    cfg: BaseBackendSettings,
    *,
    base_rest_framework: dict[str, object],
    is_test_run: bool = False,
) -> None:
    """Populate shared Django settings from a validated BaseBackendSettings instance."""
    namespace.update(
        {
            'ENVIRONMENT': cfg.ENV_ENVIRONMENT,
            'SECRET_KEY': cfg.resolved_secret_key,
            'ALLOWED_HOSTS': cfg.allowed_hosts_list,
            'CORS_ALLOWED_ORIGINS': cfg.cors_allowed_origins_list,
            'CSRF_TRUSTED_ORIGINS': cfg.csrf_trusted_origins_list,
            'SESSION_COOKIE_DOMAIN': cfg.cookie_domain,
            'CSRF_COOKIE_DOMAIN': cfg.cookie_domain,
            'REDIS_URL': cfg.ENV_REDIS_URL,
            'SENTRY_DSN': cfg.resolved_sentry_dsn,
            'LOG_LEVEL': cfg.ENV_LOG_LEVEL,
            'LANGSMITH_TRACING': cfg.ENV_LANGSMITH_TRACING,
            'LANGSMITH_PROJECT': cfg.ENV_LANGSMITH_PROJECT.strip() or 'ai-hub',
            'LANGSMITH_API_KEY': cfg.resolved_langsmith_api_key,
            'S3_BUCKET': cfg.ENV_S3_BUCKET.strip(),
            'S3_REGION': cfg.ENV_S3_REGION.strip(),
            'S3_ENDPOINT_URL': cfg.ENV_S3_ENDPOINT_URL,
            'S3_ACCESS_KEY_ID': cfg.resolved_s3_access_key_id,
            'S3_SECRET_ACCESS_KEY': cfg.resolved_s3_secret_access_key,
            'S3_PRESIGNED_TTL_SECONDS': cfg.ENV_S3_PRESIGNED_TTL_SECONDS,
            'S3_KEY_PREFIX': cfg.ENV_S3_KEY_PREFIX.strip('/'),
            'BUDGET_USER_DAILY_USD': cfg.ENV_BUDGET_USER_DAILY_USD,
            'BUDGET_USER_MONTHLY_USD': cfg.ENV_BUDGET_USER_MONTHLY_USD,
            'BUDGET_GLOBAL_DAILY_USD': cfg.ENV_BUDGET_GLOBAL_DAILY_USD,
            'BUDGET_GLOBAL_MONTHLY_USD': cfg.ENV_BUDGET_GLOBAL_MONTHLY_USD,
            'BUDGET_ESTIMATED_TURN_USD': cfg.ENV_BUDGET_ESTIMATED_TURN_USD,
            'FX_API_URL': cfg.ENV_FX_API_URL,
            'FX_STATIC_RATES': cfg.fx_static_rates_map,
            'FX_ENABLED_CURRENCIES': cfg.fx_enabled_currencies_list,
            'REST_FRAMEWORK': {
                **base_rest_framework,
                'DEFAULT_THROTTLE_RATES': {
                    'visitor_burst': cfg.ENV_THROTTLE_BURST_RATE,
                    'visitor_sustained': cfg.ENV_THROTTLE_SUSTAINED_RATE,
                },
            },
            'DATABASES': {
                'default': build_postgres_database_config(cfg, is_test_run=is_test_run),
            },
        }
    )
