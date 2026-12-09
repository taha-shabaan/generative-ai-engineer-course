from dataclasses import dataclass
from typing import Protocol

from assistant.media import ValidatedAudio,ValidatedImage
from assistant.schemas import VisionAnalysisCard, VoiceAssistantReply

# vision protocols
class VisionAnalyzer(Protocol):
    """Contract for any multimodal vision provider (Gemini, fake in tests, etc.)."""

    def analyze(
        self,
        *,
        image: ValidatedImage,
        user_prompt: str,
        history_summary: str = "",
    ) -> VisionAnalysisCard: ...


# image protocols
@dataclass(frozen=True)
class GeneratedImageResult:
    """Immutable generated or edited image returned by an ImageGenerator."""

    image_bytes: bytes
    mime_type: str
    caption: str = ""


class ImageGenerator(Protocol):
    """Contract for any Text-to-Image / Image-to-Image editing provider."""

    def generate(
        self,
        *,
        prompt: str,
        reference_image: ValidatedImage | None = None,
        aspect_ratio: str = "1:1",
    ) -> GeneratedImageResult: ...


# voice protocols
@dataclass(frozen=True)
class SynthesizedAudio:
    """Immutable browser-playable audio returned by a SpeechSynthesizer."""

    audio_bytes: bytes
    mime_type: str = "audio/wav"


class VoiceResponder(Protocol):
    """Understands a user's voice clip and returns a structured bilingual reply."""

    def respond(
        self,
        *,
        audio: ValidatedAudio,
        history_summary: str = "",
    ) -> VoiceAssistantReply: ...


class SpeechSynthesizer(Protocol):
    """Converts a concise spoken summary into playable audio bytes."""

    def synthesize(
        self,
        *,
        text: str,
        language: str = "en",
    ) -> SynthesizedAudio: ...
