from __future__ import annotations

import logging
import os
import re
import sys
import uuid
from typing import Any

import redis
import sentry_sdk
import structlog

REDACTED = '[REDACTED]'

_SENSITIVE_KEY_EXACT = frozenset({
    'password',
    'token',
    'secret',
    'card_number',
    'cvv',
    'ssn',
    'dob',
    'api_key',
    'apikey',
    'authorization',
    'cookie',
    'set-cookie',
    'access_token',
    'refresh_token',
    'oauth_token',
    'client_secret',
    'private_key',
    'credential',
    'credentials',
    'lat',
    'lng',
    'lon',
    'latitude',
    'longitude',
    'gps',
    'gps_coordinates',
    'coordinates',
    'coords',
})

_SENSITIVE_KEY_SUBSTRINGS = (
    'password',
    'secret',
    'token',
    'card_number',
    'cvv',
    'ssn',
    'dob',
    'api_key',
    'private_key',
    'authorization',
    'gps',
)

_URL_CREDS_RE = re.compile(
    r'\b((?:postgres|postgresql|redis|rediss|https?)://[^:\s/@]+:)([^@\s]+)(@)',
    re.IGNORECASE,
)
_BEARER_RE = re.compile(r'\bBearer\s+[A-Za-z0-9\-._~+/]+=*', re.IGNORECASE)
_API_TOKEN_RE = re.compile(r'\b(?:sk-[A-Za-z0-9_-]{12,}|AIza[0-9A-Za-z_-]{20,}|ghp_[A-Za-z0-9]{20,})')
_GPS_STRING_RE = re.compile(
    r'\b(lat(?:itude)?|lon(?:gitude)?|lng|gps(?:_coordinates)?)\s*[:=]\s*[-+]?\d+(?:\.\d+)?',
    re.IGNORECASE,
)


def _is_sensitive_key(key: str) -> bool:
    normalized = key.strip().lower()
    if normalized in _SENSITIVE_KEY_EXACT:
        return True
    return any(substr in normalized for substr in _SENSITIVE_KEY_SUBSTRINGS)


def _sanitize_string(value: str) -> str:
    sanitized = _URL_CREDS_RE.sub(rf'\1{REDACTED}\3', value)
    sanitized = _BEARER_RE.sub(f'Bearer {REDACTED}', sanitized)
    sanitized = _API_TOKEN_RE.sub(REDACTED, sanitized)
    sanitized = _GPS_STRING_RE.sub(rf'\1={REDACTED}', sanitized)
    return sanitized


def sanitize_payload(value: Any) -> Any:
    """Recursively redact secrets, OAuth tokens, PII keys, and raw GPS coordinates."""
    if isinstance(value, dict):
        result: dict[Any, Any] = {}
        for key, item in value.items():
            if isinstance(key, str) and _is_sensitive_key(key):
                result[key] = REDACTED
            else:
                result[key] = sanitize_payload(item)
        return result
    if isinstance(value, list):
        return [sanitize_payload(item) for item in value]
    if isinstance(value, tuple):
        return tuple(sanitize_payload(item) for item in value)
    if isinstance(value, str):
        return _sanitize_string(value)
    return value


def get_logger(name: str) -> Any:
    """Return a bound structlog logger for the given module."""
    return structlog.get_logger(name)


def bind_run_context(
    *,
    id_correlation: str | None = None,
    run_id: str | None = None,
) -> None:
    """Bind correlation and run identifiers into structlog contextvars."""
    payload: dict[str, str] = {}
    if id_correlation:
        payload['id_correlation'] = id_correlation
    if run_id:
        payload['run_id'] = run_id
    if payload:
        structlog.contextvars.bind_contextvars(**payload)


def clear_run_context() -> None:
    """Clear structlog contextvars for the current execution context."""
    structlog.contextvars.clear_contextvars()


def sanitize_log_event(
    logger: Any,
    method_name: str,
    event_dict: dict[str, Any],
) -> dict[str, Any]:
    """Unconditional structlog processor that redacts sensitive fields before emission."""
    return sanitize_payload(event_dict)


def configure_structlog(*, stream: Any = None, log_level: str = 'INFO') -> None:
    """Configure structlog JSON logging with contextvars and unconditional sanitization."""
    target_stream = stream if stream is not None else sys.stdout
    level_value = getattr(logging, log_level.upper(), logging.INFO)

    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt='iso', utc=True),
            sanitize_log_event,
            structlog.processors.JSONRenderer(),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(level_value),
        logger_factory=structlog.PrintLoggerFactory(file=target_stream),
        cache_logger_on_first_use=False,
    )


def sanitize_sentry_event(
    event: dict[str, Any],
    hint: dict[str, Any],
) -> dict[str, Any]:
    """Sentry before_send hook that attaches correlation tags and redacts sensitive data."""
    sanitized = sanitize_payload(event)
    ctx = structlog.contextvars.get_contextvars()
    tags = dict(sanitized.get('tags') or {})
    if 'id_correlation' in ctx and 'id_correlation' not in tags:
        tags['id_correlation'] = ctx['id_correlation']
    if 'run_id' in ctx and 'run_id' not in tags:
        tags['run_id'] = ctx['run_id']
    if tags:
        sanitized['tags'] = tags
    return sanitized


def init_sentry(*, dsn: str, environment: str) -> bool:
    """Initialize Sentry SDK with unconditional PII/secret sanitization when DSN is set."""
    cleaned_dsn = dsn.strip()
    if not cleaned_dsn:
        return False
    sentry_sdk.init(
        dsn=cleaned_dsn,
        environment=environment,
        before_send=sanitize_sentry_event,
        send_default_pii=False,
    )
    return True


def configure_langsmith(*, tracing_enabled: bool, api_key: str, project: str) -> bool:
    """Configure LangSmith tracing environment variables when tracing is enabled and key is set."""
    cleaned_key = api_key.strip()
    if not tracing_enabled or not cleaned_key:
        os.environ.setdefault('LANGSMITH_TRACING', 'false')
        return False
    os.environ['LANGSMITH_TRACING'] = 'true'
    os.environ['LANGCHAIN_TRACING_V2'] = 'true'
    os.environ['LANGSMITH_API_KEY'] = cleaned_key
    os.environ['LANGSMITH_PROJECT'] = project.strip() or 'ai-hub'
    return True


def check_postgres_health() -> dict[str, str]:
    """Run a lightweight PostgreSQL readiness probe with sanitized error reporting."""
    from django.db import connection

    try:
        with connection.cursor() as cursor:
            cursor.execute('SELECT 1')
            cursor.fetchone()
        return {'status': 'ok'}
    except Exception as exc:
        return {'status': 'error', 'detail': str(sanitize_payload(str(exc)))}


def check_redis_health(redis_url: str) -> dict[str, str]:
    """Run a lightweight Redis readiness probe with sanitized error reporting."""
    cleaned = redis_url.strip()
    if not cleaned:
        return {'status': 'error', 'detail': 'ENV_REDIS_URL is not configured'}
    try:
        client = redis.from_url(cleaned, socket_connect_timeout=2, socket_timeout=2)
        client.ping()
        return {'status': 'ok'}
    except Exception as exc:
        return {'status': 'error', 'detail': str(sanitize_payload(str(exc)))}


class CorrelationContextMiddleware:
    """Bind request id_correlation into structlog contextvars and Sentry scope."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        correlation_id = (
            request.META.get('HTTP_X_CORRELATION_ID', '').strip()
            or f'cor_{uuid.uuid4().hex[:12]}'
        )
        clear_run_context()
        bind_run_context(id_correlation=correlation_id)
        sentry_sdk.set_tag('id_correlation', correlation_id)
        try:
            response = self.get_response(request)
        finally:
            clear_run_context()
        if 'X-Correlation-ID' not in response:
            response['X-Correlation-ID'] = correlation_id
        return response
