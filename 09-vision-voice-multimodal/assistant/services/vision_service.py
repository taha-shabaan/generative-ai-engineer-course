# assistant/services/vision_service.py
import uuid
from dataclasses import dataclass

from django.core.files.base import ContentFile
from django.core.files.uploadedfile import UploadedFile
from django.db import transaction

from assistant.media import validate_and_normalize_image
from assistant.models import ActionMode, ConversationThread, Turn, TurnRole
from assistant.schemas import VisionAnalysisCard
from assistant.services.gemini_vision import GeminiVisionAnalyzer
from assistant.services.protocols import VisionAnalyzer

MAX_CONTEXT_TURNS = 6
DEFAULT_THREAD_TITLE = "New Conversation"


@dataclass(frozen=True)
class VisionTurnOutcome:
    user_turn: Turn
    assistant_turn: Turn
    card: VisionAnalysisCard


def _build_recent_history_summary(thread: ConversationThread) -> str:
    recent_turns = list(
        thread.turns.order_by("-created_at").values("role", "text")[:MAX_CONTEXT_TURNS]
    )
    if not recent_turns:
        return ""
    lines = [
        f"{item['role']}: {item['text'][:200]}"
        for item in reversed(recent_turns)
        if item["text"]
    ]
    return "\n".join(lines)


def process_vision_turn(
    *,
    thread: ConversationThread,
    user_prompt: str = "",
    uploaded_file: UploadedFile | None = None,
    camera_data_url: str = "",
    analyzer: VisionAnalyzer | None = None,
) -> VisionTurnOutcome:
    """
    Validates the image, calls the VisionAnalyzer outside any DB lock,
    and atomically persists both user and assistant turns.
    """
    validated_image = validate_and_normalize_image(
        uploaded_file=uploaded_file,
        camera_data_url=camera_data_url,
    )
    history_summary = _build_recent_history_summary(thread)

    active_analyzer = analyzer or GeminiVisionAnalyzer()
    card = active_analyzer.analyze(
        image=validated_image,
        user_prompt=user_prompt,
        history_summary=history_summary,
    )

    clean_prompt = user_prompt.strip()
    filename = f"vision_{uuid.uuid4().hex}.jpg"

    with transaction.atomic():
        user_turn = Turn.objects.create(
            thread=thread,
            role=TurnRole.USER,
            action_mode=ActionMode.VISION,
            text=clean_prompt or "Analyze this image",
            image=ContentFile(validated_image.jpeg_bytes, name=filename),
        )
        assistant_turn = Turn.objects.create(
            thread=thread,
            role=TurnRole.ASSISTANT,
            action_mode=ActionMode.VISION,
            text=card.description,
            structured_output=card.model_dump(mode="json"),
        )

        if thread.title == DEFAULT_THREAD_TITLE:
            thread.title = card.title[:120]
            thread.save(update_fields=["title", "updated_at"])
        else:
            thread.save(update_fields=["updated_at"])

    return VisionTurnOutcome(
        user_turn=user_turn,
        assistant_turn=assistant_turn,
        card=card,
    )
