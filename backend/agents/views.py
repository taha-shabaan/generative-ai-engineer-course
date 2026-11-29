import uuid

from rest_framework.response import Response
from rest_framework.views import APIView

from agents.identity import (
    attach_visitor_cookie,
    build_auth_me_payload,
    resolve_or_create_visitor,
)


class AuthMeView(APIView):
    """Resolve or provision the active Visitor Identity and return Guest Sandbox quota."""

    authentication_classes = []
    permission_classes = []

    def get(self, request):
        correlation_id = request.headers.get('X-Correlation-ID') or f'cor_{uuid.uuid4().hex}'
        hub_user, signed_cookie = resolve_or_create_visitor(request)
        payload = build_auth_me_payload(hub_user)
        response = Response(payload, status=200)
        response['X-Correlation-ID'] = correlation_id
        attach_visitor_cookie(response, signed_cookie)
        return response
