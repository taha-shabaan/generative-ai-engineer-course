"""DRF burst and sustained rate throttling with structured 429 responses."""

from __future__ import annotations

import math
import uuid

from rest_framework.exceptions import Throttled
from rest_framework.response import Response
from rest_framework.settings import api_settings
from rest_framework.throttling import SimpleRateThrottle
from rest_framework.views import exception_handler

from agents.identity import (
    OAUTH_SESSION_COOKIE_NAME,
    VISITOR_COOKIE_NAME,
    unsign_oauth_session,
    unsign_visitor_id,
)


def _resolve_throttle_ident(request) -> str:
    """Resolve stable Visitor Identity key for throttling, falling back to client IP."""
    oauth_cookie = request.COOKIES.get(OAUTH_SESSION_COOKIE_NAME)
    if oauth_cookie:
        sub = unsign_oauth_session(oauth_cookie)
        if sub:
            return f'oauth:{sub}'

    visitor_cookie = request.COOKIES.get(VISITOR_COOKIE_NAME)
    if visitor_cookie:
        vis = unsign_visitor_id(visitor_cookie)
        if vis:
            return f'visitor:{vis}'

    forwarded = request.META.get('HTTP_X_FORWARDED_FOR', '')
    if forwarded:
        ip = forwarded.split(',')[0].strip()
        if ip:
            return f'ip:{ip}'
    return f"ip:{request.META.get('REMOTE_ADDR', 'unknown')}"


class VisitorBurstThrottle(SimpleRateThrottle):
    """Short-window burst rate limit keyed by Visitor Identity or IP."""

    scope = 'visitor_burst'

    def get_rate(self):
        return api_settings.DEFAULT_THROTTLE_RATES.get(self.scope)

    def get_cache_key(self, request, view):
        ident = _resolve_throttle_ident(request)
        return self.cache_format % {'scope': self.scope, 'ident': ident}


class VisitorSustainedThrottle(SimpleRateThrottle):
    """Sustained hourly rate limit keyed by Visitor Identity or IP."""

    scope = 'visitor_sustained'

    def get_rate(self):
        return api_settings.DEFAULT_THROTTLE_RATES.get(self.scope)

    def get_cache_key(self, request, view):
        ident = _resolve_throttle_ident(request)
        return self.cache_format % {'scope': self.scope, 'ident': ident}


def custom_exception_handler(exc: Exception, context: dict) -> Response | None:
    """Return structured JSON envelopes for DRF Throttled (429) responses."""
    response = exception_handler(exc, context)
    if response is None:
        return None

    if isinstance(exc, Throttled):
        request = context.get('request')
        correlation_id = ''
        if request is not None:
            correlation_id = (
                request.headers.get('X-Correlation-ID') or ''
            ).strip()
        if not correlation_id:
            correlation_id = f'cor_{uuid.uuid4().hex}'

        retry_after = max(1, int(math.ceil(exc.wait or 1)))
        payload = {
            'code': 'RATE_LIMITED',
            'message': f'Too many requests. Please retry in {retry_after} seconds.',
            'id_correlation': correlation_id,
            'error_class': 'transient',
            'retry_after_seconds': retry_after,
        }
        throttled_response = Response(payload, status=429)
        throttled_response['Retry-After'] = str(retry_after)
        throttled_response['X-Correlation-ID'] = correlation_id
        return throttled_response

    return response
