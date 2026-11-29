import uuid

from rest_framework.response import Response
from rest_framework.views import APIView

from agents.identity import (
    attach_visitor_cookie,
    build_auth_me_payload,
    resolve_or_create_visitor,
)
from agents.model_catalog import get_models_catalog


def _resolve_correlation_id(request) -> str:
    return request.headers.get('X-Correlation-ID') or f'cor_{uuid.uuid4().hex}'


class AuthMeView(APIView):
    """Resolve or provision the active Visitor Identity and return Guest Sandbox quota."""

    authentication_classes = []
    permission_classes = []

    def get(self, request):
        correlation_id = _resolve_correlation_id(request)
        hub_user, signed_cookie = resolve_or_create_visitor(request)
        payload = build_auth_me_payload(hub_user)
        response = Response(payload, status=200)
        response['X-Correlation-ID'] = correlation_id
        attach_visitor_cookie(response, signed_cookie)
        return response


class ModelsCatalogView(APIView):
    """Return Cloud and Local Model Profiles with 30s-cached local runtime probing."""

    authentication_classes = []
    permission_classes = []

    def get(self, request):
        correlation_id = _resolve_correlation_id(request)
        refresh_param = str(request.query_params.get('refresh', '')).strip().lower()
        force_refresh = refresh_param in {'1', 'true', 'yes'}
        payload = get_models_catalog(force_refresh=force_refresh)
        response = Response(payload, status=200)
        response['X-Correlation-ID'] = correlation_id
        return response


class ModelsRefreshView(APIView):
    """Force-refresh Local Model Profiles by bypassing the 30s cache."""

    authentication_classes = []
    permission_classes = []

    def post(self, request):
        correlation_id = _resolve_correlation_id(request)
        payload = get_models_catalog(force_refresh=True)
        response = Response(payload, status=200)
        response['X-Correlation-ID'] = correlation_id
        return response
