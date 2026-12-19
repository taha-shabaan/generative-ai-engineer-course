"""Thin DRF stub views for `identity` — keeps the frontend working while you build DDD layers."""

from rest_framework import status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

SAMPLE_GUEST = {
    "owner_type": "guest",
    "owner_id": "guest-sample-0001",
    "display_name": "Guest Learner",
    "quota": {
        "turns_used": 0,
        "turns_limit": 20,
        "threads_used": 0,
        "threads_limit": 5,
        "window_hours": 24,
    },
}


class AuthMeView(APIView):
    def get(self, request: Request) -> Response:
        # TODO: Replace with `identity.application.use_cases.GetCurrentVisitorUseCase`.
        return Response(SAMPLE_GUEST, status=status.HTTP_200_OK)


class AuthOAuthView(APIView):
    def post(self, request: Request) -> Response:
        # TODO: Replace with `identity.application.use_cases.SignInWithOAuthUseCase`.
        return Response(
            {
                **SAMPLE_GUEST,
                "owner_type": "authenticated",
                "owner_id": "user-sample-0001",
                "display_name": "Signed-In Learner",
                "email": "learner@example.com",
                "quota": None,
            },
            status=status.HTTP_200_OK,
        )


class AuthLogoutView(APIView):
    def post(self, request: Request) -> Response:
        # TODO: Replace with `identity.application.use_cases.LogoutUseCase`.
        return Response(status=status.HTTP_204_NO_CONTENT)
