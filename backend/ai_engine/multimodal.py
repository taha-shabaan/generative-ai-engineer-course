"""Pure-Python Multimodal Provider and Speech Transcriber factories (ADR 0005 / ADR 0006)."""

from __future__ import annotations

import os
from typing import Any, Protocol, runtime_checkable

import httpx

IMAGE_PROVIDER_MODELS: dict[str, str] = {
    'google': 'imagen-3.0-generate-002',
    'openai': 'dall-e-3',
}


class SttUnavailableError(RuntimeError):
    """Raised when no speech-to-text provider API key is configured."""


@runtime_checkable
class SpeechTranscriber(Protocol):
    """Speech-to-text provider seam for Voice Capability Toggle."""

    def transcribe(self, audio_bytes: bytes, filename: str, mime_type: str) -> dict[str, Any]:
        """Transcribe an audio clip and return {'transcript': ..., ...}."""
        ...


class WhisperSpeechTranscriber:
    """Groq / OpenAI Whisper speech-to-text adapter."""

    def transcribe(self, audio_bytes: bytes, filename: str, mime_type: str) -> dict[str, Any]:
        groq_key = os.environ.get('GROQ_API_KEY', '').strip()
        openai_key = os.environ.get('OPENAI_API_KEY', '').strip()

        if groq_key:
            endpoint = 'https://api.groq.com/openai/v1/audio/transcriptions'
            api_key = groq_key
            model = 'whisper-large-v3-turbo'
        elif openai_key:
            endpoint = 'https://api.openai.com/v1/audio/transcriptions'
            api_key = openai_key
            model = 'whisper-1'
        else:
            raise SttUnavailableError(
                'Voice transcription requires GROQ_API_KEY or OPENAI_API_KEY to be configured.'
            )

        response = httpx.post(
            endpoint,
            headers={'Authorization': f'Bearer {api_key}'},
            files={'file': (filename, audio_bytes, mime_type)},
            data={'model': model, 'response_format': 'verbose_json'},
            timeout=30.0,
        )
        response.raise_for_status()
        payload = response.json()
        result: dict[str, Any] = {
            'transcript': str(payload.get('text', '')).strip(),
        }
        if payload.get('language'):
            result['language'] = str(payload['language'])
        if payload.get('duration') is not None:
            result['duration_ms'] = int(float(payload['duration']) * 1000)
        return result


_default_speech_transcriber = WhisperSpeechTranscriber()


def transcribe_audio(
    audio_bytes: bytes,
    filename: str,
    mime_type: str,
    *,
    transcriber: SpeechTranscriber | None = None,
) -> dict[str, Any]:
    """Transcribe an uploaded audio clip using the active SpeechTranscriber."""
    active_transcriber = transcriber or _default_speech_transcriber
    return active_transcriber.transcribe(audio_bytes, filename, mime_type)


@runtime_checkable
class ImageProvider(Protocol):
    """Pluggable Multimodal Provider interface for image generation (ADR 0005)."""

    provider_name: str
    model_name: str

    def generate(self, prompt: str) -> str | None:
        """Generate an image for prompt and return its URL/data-URI or None when unconfigured."""
        ...


class OpenAiImageProvider:
    """OpenAI DALL-E 3 Multimodal Provider adapter (ADR 0005)."""

    provider_name = 'openai'
    model_name = IMAGE_PROVIDER_MODELS['openai']

    def generate(self, prompt: str) -> str | None:
        openai_key = os.environ.get('OPENAI_API_KEY', '').strip()
        if not openai_key:
            return None
        response = httpx.post(
            'https://api.openai.com/v1/images/generations',
            headers={'Authorization': f'Bearer {openai_key}'},
            json={
                'model': self.model_name,
                'prompt': prompt,
                'n': 1,
                'size': '1024x1024',
            },
            timeout=60.0,
        )
        response.raise_for_status()
        item = (response.json().get('data') or [{}])[0]
        if item.get('url'):
            return str(item['url'])
        if item.get('b64_json'):
            return f"data:image/png;base64,{item['b64_json']}"
        return None


class GoogleImagenProvider:
    """Google Imagen 3 Multimodal Provider adapter (ADR 0005)."""

    provider_name = 'google'
    model_name = IMAGE_PROVIDER_MODELS['google']

    def generate(self, prompt: str) -> str | None:
        gemini_key = (
            os.environ.get('GEMINI_API_KEY') or os.environ.get('GOOGLE_API_KEY', '')
        ).strip()
        if not gemini_key:
            return None
        response = httpx.post(
            f'https://generativelanguage.googleapis.com/v1beta/models/{self.model_name}:predict',
            headers={'x-goog-api-key': gemini_key},
            json={
                'instances': [{'prompt': prompt}],
                'parameters': {'sampleCount': 1},
            },
            timeout=60.0,
        )
        response.raise_for_status()
        prediction = (response.json().get('predictions') or [{}])[0]
        b64_data = prediction.get('bytesBase64Encoded')
        if not b64_data:
            return None
        mime_type = str(prediction.get('mimeType') or 'image/png')
        return f'data:{mime_type};base64,{b64_data}'


def get_configured_image_provider() -> str:
    """Return the configured Multimodal Provider for Image Gen (ADR 0005)."""
    provider = os.environ.get('IMAGE_PROVIDER', 'google').strip().lower()
    if provider == 'gemini':
        return 'google'
    return provider if provider in IMAGE_PROVIDER_MODELS else 'google'


def get_image_provider(provider: str | None = None) -> ImageProvider:
    """Instantiate the configured ImageProvider adapter (ADR 0005)."""
    raw_provider = (provider or get_configured_image_provider()).strip().lower()
    resolved = 'google' if raw_provider == 'gemini' else raw_provider
    if resolved == 'openai':
        return OpenAiImageProvider()
    return GoogleImagenProvider()
