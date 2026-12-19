"""Thin DRF stub views for `conversations` — keeps chat, threads, upload & voice UI working."""

from datetime import datetime, timezone
import json
import uuid

from django.http import StreamingHttpResponse
from rest_framework import status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _sample_thread(thread_id: str | None = None, agent_id: str = "general", title: str = "Sample DDD Thread") -> dict[str, object]:
    now = _now_iso()
    return {
        "id": thread_id or str(uuid.uuid4()),
        "title": title,
        "is_title_custom": False,
        "agent_id": agent_id,
        "owner_type": "guest",
        "owner_id": "guest-sample-0001",
        "is_pinned": False,
        "created_at": now,
        "updated_at": now,
        "turns": [],
    }


class ThreadListCreateView(APIView):
    def get(self, request: Request) -> Response:
        # TODO: Replace with `conversations.application.use_cases.ListThreadsUseCase`.
        return Response({"threads": []}, status=status.HTTP_200_OK)

    def post(self, request: Request) -> Response:
        # TODO: Replace with `conversations.application.use_cases.CreateThreadUseCase`.
        agent_id = str(request.data.get("agent_id", "general"))
        title = str(request.data.get("title") or "New Conversation")
        return Response(_sample_thread(agent_id=agent_id, title=title), status=status.HTTP_201_CREATED)


class ThreadDetailView(APIView):
    def get(self, request: Request, thread_id: uuid.UUID) -> Response:
        # TODO: Replace with `conversations.application.use_cases.GetThreadUseCase`.
        return Response(_sample_thread(thread_id=str(thread_id)), status=status.HTTP_200_OK)

    def patch(self, request: Request, thread_id: uuid.UUID) -> Response:
        # TODO: Replace with `conversations.application.use_cases.UpdateThreadUseCase`.
        thread = _sample_thread(
            thread_id=str(thread_id),
            title=str(request.data.get("title") or "Sample DDD Thread"),
        )
        if "is_pinned" in request.data:
            thread["is_pinned"] = bool(request.data["is_pinned"])
        return Response(thread, status=status.HTTP_200_OK)

    def delete(self, request: Request, thread_id: uuid.UUID) -> Response:
        # TODO: Replace with `conversations.application.use_cases.DeleteThreadUseCase`.
        return Response(status=status.HTTP_204_NO_CONTENT)


class ChatView(APIView):
    def post(self, request: Request) -> StreamingHttpResponse:
        # TODO: Replace with `conversations.application.use_cases.StreamChatTurnUseCase`.
        thread_id = str(request.data.get("thread_id") or uuid.uuid4())
        turn_id = str(uuid.uuid4())
        correlation_id = f"corr-{uuid.uuid4().hex[:8]}"
        user_message = str(request.data.get("message") or "").strip()
        model_id = str(request.data.get("model_id") or "gemini-2.5-flash")
        agent_id = str(request.data.get("agent_id") or "general")
        reply = (
            f"[DDD Stub Reply] Received: '{user_message}'. "
            "Implement `conversations/application/use_cases.py` and "
            "`conversations/infrastructure/llm.py` to wire real AI responses."
        )

        def event_stream():
            events = [
                {
                    "type": "turn.started",
                    "thread_id": thread_id,
                    "turn_id": turn_id,
                    "id_correlation": correlation_id,
                },
                {"type": "token.delta", "delta": reply},
                {
                    "type": "turn.completed",
                    "thread_id": thread_id,
                    "turn": {
                        "id": turn_id,
                        "role": "assistant",
                        "content": reply,
                        "created_at": _now_iso(),
                        "model_id": model_id,
                        "model_name": "Sample Model",
                        "model_tier": "cloud",
                        "latency_ms": 5,
                        "agent_id": agent_id,
                        "artifacts": [],
                    },
                },
            ]
            for ev in events:
                yield f"data: {json.dumps(ev)}\n\n"
            yield "data: [DONE]\n\n"

        return StreamingHttpResponse(event_stream(), content_type="text/event-stream")


class UploadView(APIView):
    def post(self, request: Request) -> Response:
        # TODO: Replace with `conversations.application.use_cases.UploadAttachmentUseCase`.
        uploaded = request.FILES.get("file")
        return Response(
            {
                "id": str(uuid.uuid4()),
                "filename": uploaded.name if uploaded else "sample.png",
                "mime_type": uploaded.content_type if uploaded else "image/png",
                "size_bytes": uploaded.size if uploaded else 0,
            },
            status=status.HTTP_201_CREATED,
        )


class VoiceTranscribeView(APIView):
    def post(self, request: Request) -> Response:
        # TODO: Replace with `conversations.application.use_cases.TranscribeVoiceUseCase`.
        return Response(
            {
                "transcript": "[Sample transcript] Wire `conversations/infrastructure/multimodal.py`.",
                "language": "en",
                "duration_ms": 1000,
            },
            status=status.HTTP_200_OK,
        )
