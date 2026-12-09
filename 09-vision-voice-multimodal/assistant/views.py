# assistant/views.py
from django.conf import settings
from django.http import HttpRequest, HttpResponse
from django.shortcuts import render
from rest_framework import status
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from assistant.exceptions import (
    AIServiceError,
    MediaValidationError,
    QuotaExceededError,
)
from assistant.models import ConversationThread
from assistant.quotas import consume_daily_quota, get_client_ip, get_remaining_quota
from assistant.serializers import ConversationThreadSerializer, TurnSerializer
from assistant.services.image_gen_service import process_image_generation_turn
from assistant.services.vision_service import process_vision_turn
from assistant.services.voice_service import process_voice_turn
from assistant.sessions import (
    get_or_create_active_thread,
    get_or_create_guest_session_key,
)


def workspace_view(request: HttpRequest) -> HttpResponse:
    """Renders the unified Vision & Voice workspace UI (built in Step 8)."""
    get_or_create_guest_session_key(request)
    return render(request, "assistant/workspace.html")


class AssistantAPIView(APIView):
    """Base APIView that maps domain exceptions into consistent JSON error payloads."""

    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def handle_exception(self, exc: Exception) -> Response:
        if isinstance(exc, MediaValidationError):
            return Response(
                {"error": {"code": "MEDIA_VALIDATION_ERROR", "detail": str(exc)}},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if isinstance(exc, QuotaExceededError):
            return Response(
                {"error": {"code": "QUOTA_EXCEEDED", "detail": str(exc)}},
                status=status.HTTP_429_TOO_MANY_REQUESTS,
            )
        if isinstance(exc, AIServiceError):
            return Response(
                {"error": {"code": "AI_SERVICE_UNAVAILABLE", "detail": str(exc)}},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        return super().handle_exception(exc)

    def _quota_snapshot(self, request: Request, session_key: str) -> dict[str, int]:
        client_ip = get_client_ip(request)
        return {
            "image_generation_remaining": get_remaining_quota(
                action="image_generation",
                session_key=session_key,
                client_ip=client_ip,
                limit=settings.DAILY_IMAGE_GEN_LIMIT,
            ),
            "voice_remaining": get_remaining_quota(
                action="voice",
                session_key=session_key,
                client_ip=client_ip,
                limit=settings.DAILY_VOICE_LIMIT,
            ),
        }


class ActiveThreadView(AssistantAPIView):
    """GET /api/v1/thread/ — returns the guest's active thread, turns, and quotas."""

    def get(self, request: Request) -> Response:
        thread = get_or_create_active_thread(
            request,
            thread_id=request.query_params.get("thread_id"),
        )
        serializer = ConversationThreadSerializer(thread, context={"request": request})
        return Response(
            {
                "thread": serializer.data,
                "quotas": self._quota_snapshot(request, thread.session_key),
            }
        )


class ResetThreadView(AssistantAPIView):
    """POST /api/v1/thread/reset/ — starts a fresh conversation thread."""

    def post(self, request: Request) -> Response:
        session_key = get_or_create_guest_session_key(request)
        thread = ConversationThread.objects.create(session_key=session_key)
        serializer = ConversationThreadSerializer(thread, context={"request": request})
        return Response(
            {
                "thread": serializer.data,
                "quotas": self._quota_snapshot(request, session_key),
            },
            status=status.HTTP_201_CREATED,
        )


class VisionAnalyzeView(AssistantAPIView):
    """POST /api/v1/vision/ — upload/camera image + optional prompt -> 5-field card."""

    def post(self, request: Request) -> Response:
        thread = get_or_create_active_thread(
            request,
            thread_id=request.data.get("thread_id"),
        )
        outcome = process_vision_turn(
            thread=thread,
            user_prompt=str(request.data.get("prompt", "")),
            uploaded_file=request.FILES.get("image"),
            camera_data_url=str(request.data.get("camera_image", "")),
        )
        return Response(
            {
                "thread_id": str(thread.id),
                "thread_title": thread.title,
                "user_turn": TurnSerializer(outcome.user_turn, context={"request": request}).data,
                "assistant_turn": TurnSerializer(
                    outcome.assistant_turn, context={"request": request}
                ).data,
                "quotas": self._quota_snapshot(request, thread.session_key),
            },
            status=status.HTTP_201_CREATED,
        )


class ImageGenerateView(AssistantAPIView):
    """POST /api/v1/generate-image/ — Text-to-Image or conversational Image Editing."""

    def post(self, request: Request) -> Response:
        thread = get_or_create_active_thread(
            request,
            thread_id=request.data.get("thread_id"),
        )
        consume_daily_quota(
            action="image_generation",
            session_key=thread.session_key,
            client_ip=get_client_ip(request),
            limit=settings.DAILY_IMAGE_GEN_LIMIT,
        )

        use_latest_raw = str(request.data.get("use_latest_thread_image", "false")).lower()
        use_latest = use_latest_raw in {"1", "true", "yes", "on"}

        outcome = process_image_generation_turn(
            thread=thread,
            prompt=str(request.data.get("prompt", "")),
            aspect_ratio=str(request.data.get("aspect_ratio", "1:1")),
            uploaded_file=request.FILES.get("image"),
            camera_data_url=str(request.data.get("camera_image", "")),
            use_latest_thread_image=use_latest,
        )
        return Response(
            {
                "thread_id": str(thread.id),
                "thread_title": thread.title,
                "used_reference_image": outcome.used_reference_image,
                "user_turn": TurnSerializer(outcome.user_turn, context={"request": request}).data,
                "assistant_turn": TurnSerializer(
                    outcome.assistant_turn, context={"request": request}
                ).data,
                "quotas": self._quota_snapshot(request, thread.session_key),
            },
            status=status.HTTP_201_CREATED,
        )


class VoiceAskView(AssistantAPIView):
    """POST /api/v1/voice/ — Push-to-Talk clip -> bilingual reply + WAV audio."""

    def post(self, request: Request) -> Response:
        uploaded_audio = request.FILES.get("audio")
        if uploaded_audio is None:
            raise MediaValidationError("Please record and attach an audio clip.")

        thread = get_or_create_active_thread(
            request,
            thread_id=request.data.get("thread_id"),
        )
        consume_daily_quota(
            action="voice",
            session_key=thread.session_key,
            client_ip=get_client_ip(request),
            limit=settings.DAILY_VOICE_LIMIT,
        )

        duration_raw = request.data.get("duration_seconds")
        reported_duration = float(duration_raw) if duration_raw not in (None, "") else None

        outcome = process_voice_turn(
            thread=thread,
            uploaded_audio=uploaded_audio,
            reported_duration_seconds=reported_duration,
        )
        return Response(
            {
                "thread_id": str(thread.id),
                "thread_title": thread.title,
                "user_turn": TurnSerializer(outcome.user_turn, context={"request": request}).data,
                "assistant_turn": TurnSerializer(
                    outcome.assistant_turn, context={"request": request}
                ).data,
                "quotas": self._quota_snapshot(request, thread.session_key),
            },
            status=status.HTTP_201_CREATED,
        )
