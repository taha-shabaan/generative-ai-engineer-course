# assistant/services/gemini_voice.py
import io
import logging
import subprocess
import wave

from django.conf import settings
from google import genai
from google.genai import errors as genai_errors
from google.genai import types
from pydantic import ValidationError

from assistant.exceptions import AIServiceError
from assistant.media import ValidatedAudio
from assistant.schemas import VoiceAssistantReply, gemini_json_schema
from assistant.services.protocols import SynthesizedAudio

logger = logging.getLogger(__name__)

VOICE_SYSTEM_INSTRUCTION = (
    "You are a helpful bilingual (Arabic and English) voice assistant. "
    "Listen to the user's audio clip, auto-detect whether they are speaking Arabic ('ar') "
    "or English ('en'), transcribe what they said, and reply in the SAME language. "
    "Keep `spoken_summary` natural and concise (1-3 sentences) for audio playback, "
    "and put any extra detail in `detailed_answer`."
)

REQUEST_TIMEOUT_MS = 45_000
PCM_SAMPLE_RATE_HZ = 24_000
PCM_CHANNELS = 1
PCM_SAMPLE_WIDTH_BYTES = 2  # 16-bit signed PCM


def _build_genai_client(api_key: str) -> genai.Client:
    if not api_key:
        raise AIServiceError("GEMINI_API_KEY is not configured.")
    return genai.Client(
        api_key=api_key,
        http_options=types.HttpOptions(
            timeout=REQUEST_TIMEOUT_MS,
            retry_options=types.HttpRetryOptions(
                attempts=3,
                initial_delay=1.0,
                max_delay=16.0,
                http_status_codes=[408, 429, 500, 502, 503, 504],
            ),
        ),
    )


def _pcm_to_wav(pcm_bytes: bytes) -> bytes:
    """Wraps raw 24kHz 16-bit mono PCM bytes in a standard RIFF WAV header."""
    if pcm_bytes.startswith(b"RIFF") and pcm_bytes[8:12] == b"WAVE":
        return pcm_bytes

    buf = io.BytesIO()
    with wave.open(buf, "wb") as wav_file:
        wav_file.setnchannels(PCM_CHANNELS)
        wav_file.setsampwidth(PCM_SAMPLE_WIDTH_BYTES)
        wav_file.setframerate(PCM_SAMPLE_RATE_HZ)
        wav_file.writeframes(pcm_bytes)
    return buf.getvalue()


class GeminiVoiceResponder:
    """Understands voice clips directly via multimodal Gemini and returns structured JSON."""

    def __init__(
        self,
        *,
        api_key: str | None = None,
        model_name: str | None = None,
    ) -> None:
        self._api_key = (api_key if api_key is not None else settings.GEMINI_API_KEY).strip()
        self._model_name = model_name or settings.GEMINI_VISION_MODEL
        self._client: genai.Client | None = None

    def _get_client(self) -> genai.Client:
        if self._client is None:
            self._client = _build_genai_client(self._api_key)
        return self._client

    def respond(
        self,
        *,
        audio: ValidatedAudio,
        history_summary: str = "",
    ) -> VoiceAssistantReply:
        prompt = (
            f"Recent conversation context:\n{history_summary}\n\n"
            "Listen to the attached audio and respond."
            if history_summary.strip()
            else "Listen to the attached audio and respond."
        )

        audio_part = types.Part.from_bytes(
            data=audio.audio_bytes,
            mime_type=audio.mime_type,
        )

        try:
            response = self._get_client().models.generate_content(
                model=self._model_name,
                contents=[audio_part, prompt],
                config=types.GenerateContentConfig(
                    system_instruction=VOICE_SYSTEM_INSTRUCTION,
                    response_mime_type="application/json",
                    response_schema=gemini_json_schema(VoiceAssistantReply),
                    temperature=0.3,
                ),
            )
        except genai_errors.APIError as exc:
            logger.warning("Gemini Voice API error [%s]: %s", exc.code, exc.message)
            raise AIServiceError("Voice assistant is temporarily unavailable. Please try again.") from exc
        except Exception as exc:
            logger.exception("Unexpected error calling Gemini Voice API.")
            raise AIServiceError("Failed to process voice clip.") from exc

        if isinstance(response.parsed, VoiceAssistantReply):
            return response.parsed

        raw_text = (response.text or "").strip()
        if not raw_text:
            raise AIServiceError("Voice model returned an empty response.")

        try:
            return VoiceAssistantReply.model_validate_json(raw_text)
        except ValidationError as exc:
            logger.warning("Gemini Voice output failed schema validation: %s", exc)
            raise AIServiceError("Voice model returned an invalid structured response.") from exc


class GeminiSpeechSynthesizer:
    """Synthesizes concise text replies into browser-playable WAV audio via Gemini TTS."""

    def __init__(
        self,
        *,
        api_key: str | None = None,
        model_name: str | None = None,
        voice_name: str | None = None,
    ) -> None:
        self._api_key = (api_key if api_key is not None else settings.GEMINI_API_KEY).strip()
        self._model_name = model_name or settings.GEMINI_TTS_MODEL
        self._voice_name = voice_name or settings.GEMINI_TTS_VOICE
        self._client: genai.Client | None = None

    def _get_client(self) -> genai.Client:
        if self._client is None:
            self._client = _build_genai_client(self._api_key)
        return self._client

    def synthesize(
        self,
        *,
        text: str,
        language: str = "en",
    ) -> SynthesizedAudio:
        clean_text = text.strip()
        if not clean_text:
            raise AIServiceError("Cannot synthesize empty speech text.")

        try:
            response = self._get_client().models.generate_content(
                model=self._model_name,
                contents=clean_text,
                config=types.GenerateContentConfig(
                    response_modalities=["AUDIO"],
                    speech_config=types.SpeechConfig(
                        voice_config=types.VoiceConfig(
                            prebuilt_voice_config=types.PrebuiltVoiceConfig(
                                voice_name=self._voice_name,
                            )
                        )
                    ),
                ),
            )
        except genai_errors.APIError as exc:
            logger.warning(
                "Gemini TTS API error [%s]: %s; falling back to gTTS.",
                exc.code,
                exc.message,
            )
            return self._synthesize_with_gtts(clean_text, language)
        except Exception as exc:
            logger.exception("Unexpected error calling Gemini TTS API.")
            raise AIServiceError("Failed to synthesize speech audio.") from exc

        for part in response.parts or []:
            if part.inline_data is not None and part.inline_data.data:
                wav_bytes = _pcm_to_wav(part.inline_data.data)
                return SynthesizedAudio(audio_bytes=wav_bytes, mime_type="audio/wav")

        raise AIServiceError("TTS model did not return audio data.")

    @staticmethod
    def _synthesize_with_gtts(text: str, language: str) -> SynthesizedAudio:
        """Fallback TTS using gTTS + ffmpeg when Gemini TTS is unavailable on the API key."""
        try:
            from gtts import gTTS

            mp3_buf = io.BytesIO()
            lang_code = "ar" if language.lower().startswith("ar") else "en"
            gTTS(text=text, lang=lang_code).write_to_fp(mp3_buf)
            proc = subprocess.run(
                [
                    "ffmpeg",
                    "-y",
                    "-f",
                    "mp3",
                    "-i",
                    "pipe:0",
                    "-ar",
                    str(PCM_SAMPLE_RATE_HZ),
                    "-ac",
                    str(PCM_CHANNELS),
                    "-f",
                    "wav",
                    "pipe:1",
                ],
                input=mp3_buf.getvalue(),
                capture_output=True,
                timeout=20,
                check=True,
            )
            if not proc.stdout:
                raise ValueError("ffmpeg produced empty WAV output.")
            return SynthesizedAudio(audio_bytes=proc.stdout, mime_type="audio/wav")
        except Exception as exc:
            logger.warning("gTTS fallback failed: %s", exc)
            raise AIServiceError("Voice synthesis is temporarily unavailable.") from exc
