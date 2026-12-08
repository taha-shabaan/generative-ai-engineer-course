# assistant/services/voice_service.py
import uuid
from dataclasses import dataclass

from django.core.files.base import ContentFile
from django.core.files.uploadedfile import UploadedFile
from django.db import transaction

from assistant.media import validate_audio_clip
from assistant.models import ActionMode, ConversationThread, Turn, TurnRole
from assistant.schemas import VoiceAssistantReply
from assistant.services.gemini_voice import (
    GeminiSpeechSynthesizer,
    GeminiVoiceResponder,
)
from assistant.services.protocols import SpeechSynthesizer, VoiceResponder
from assistant.services.vision_service import (
    DEFAULT_THREAD_TITLE,
    _build_recent_history_summary,
)

AUDIO_MIME_TO_EXT = {
    "audio/webm": "webm",
    "audio/ogg": "ogg",
    "audio/wav": "wav",
    "audio/x-wav": "wav",
    "audio/mp4": "m4a",
    "audio/mpeg": "mp3",
}


@dataclass(frozen=True)
class VoiceTurnOutcome:
    user_turn: Turn
    assistant_turn: Turn
    reply: VoiceAssistantReply


def process_voice_turn(
    *,
    thread: ConversationThread,
    uploaded_audio: UploadedFile,
    reported_duration_seconds: float | None = None,
    responder: VoiceResponder | None = None,
    synthesizer: SpeechSynthesizer | None = None,
) -> VoiceTurnOutcome:
    """
    Validates the voice clip, generates a structured bilingual reply + TTS audio
    outside any DB lock, and atomically persists both turns.
    """
    validated_audio = validate_audio_clip(
        uploaded_audio=uploaded_audio,
        reported_duration_seconds=reported_duration_seconds,
    )
    history_summary = _build_recent_history_summary(thread)

    active_responder = responder or GeminiVoiceResponder()
    reply = active_responder.respond(
        audio=validated_audio,
        history_summary=history_summary,
    )

    active_synthesizer = synthesizer or GeminiSpeechSynthesizer()
    synthesized = active_synthesizer.synthesize(
        text=reply.spoken_summary,
        language=reply.detected_language,
    )

    user_ext = AUDIO_MIME_TO_EXT.get(validated_audio.mime_type, "webm")
    user_audio_name = f"voice_in_{uuid.uuid4().hex}.{user_ext}"
    reply_audio_name = f"voice_out_{uuid.uuid4().hex}.wav"

    with transaction.atomic():
        user_turn = Turn.objects.create(
            thread=thread,
            role=TurnRole.USER,
            action_mode=ActionMode.VOICE,
            text=reply.transcript,
            audio=ContentFile(validated_audio.audio_bytes, name=user_audio_name),
        )
        assistant_turn = Turn.objects.create(
            thread=thread,
            role=TurnRole.ASSISTANT,
            action_mode=ActionMode.VOICE,
            text=reply.detailed_answer,
            structured_output=reply.model_dump(mode="json"),
            audio=ContentFile(synthesized.audio_bytes, name=reply_audio_name),
        )

        if thread.title == DEFAULT_THREAD_TITLE:
            thread.title = reply.transcript[:120]
            thread.save(update_fields=["title", "updated_at"])
        else:
            thread.save(update_fields=["updated_at"])

    return VoiceTurnOutcome(
        user_turn=user_turn,
        assistant_turn=assistant_turn,
        reply=reply,
    )
