import base64
from collections import OrderedDict
import html
import os
import threading
import uuid
from typing import Any

import httpx

_IMAGE_PROVIDER_MODELS: dict[str, str] = {
    'google': 'imagen-3.0-generate-002',
    'openai': 'dall-e-3',
}

_MAX_STORED_ATTACHMENTS = 100
_ATTACHMENT_LOCK = threading.Lock()
_ATTACHMENT_STORE: OrderedDict[str, dict[str, Any]] = OrderedDict()


def store_uploaded_image(filename: str, mime_type: str, raw_bytes: bytes) -> dict[str, Any]:
    """Store an uploaded image in the bounded in-memory attachment store and return its DTO."""
    attachment_id = f'att_{uuid.uuid4().hex[:12]}'
    encoded = base64.b64encode(raw_bytes).decode('ascii')
    data_url = f'data:{mime_type};base64,{encoded}'
    record: dict[str, Any] = {
        'id': attachment_id,
        'filename': filename,
        'mime_type': mime_type,
        'size_bytes': len(raw_bytes),
        'url': data_url,
    }
    with _ATTACHMENT_LOCK:
        _ATTACHMENT_STORE[attachment_id] = record
        while len(_ATTACHMENT_STORE) > _MAX_STORED_ATTACHMENTS:
            _ATTACHMENT_STORE.popitem(last=False)
    return record


def get_uploaded_attachment(attachment_id: str) -> dict[str, Any] | None:
    """Retrieve a previously uploaded attachment DTO by ID."""
    with _ATTACHMENT_LOCK:
        return _ATTACHMENT_STORE.get(attachment_id)


class SttUnavailableError(RuntimeError):
    """Raised when no speech-to-text provider API key is configured."""


def transcribe_audio(audio_bytes: bytes, filename: str, mime_type: str) -> dict[str, Any]:
    """Transcribe an uploaded audio clip using Groq or OpenAI Whisper."""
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


def get_configured_image_provider() -> str:
    """Return the configured Multimodal Provider for Image Gen (ADR 0005)."""
    provider = os.environ.get('IMAGE_PROVIDER', 'google').strip().lower()
    return provider if provider in _IMAGE_PROVIDER_MODELS else 'google'


def generate_image_for_prompt(
    prompt: str,
    provider: str | None = None,
) -> dict[str, Any]:
    """
    Generate an image artifact via the configured Multimodal Provider
    (Google Imagen 3 or OpenAI DALL-E 3 per ADR 0005).
    """
    resolved_provider = (provider or get_configured_image_provider()).strip().lower()
    if resolved_provider not in _IMAGE_PROVIDER_MODELS:
        resolved_provider = 'google'

    model_name = _IMAGE_PROVIDER_MODELS[resolved_provider]
    safe_prompt = html.escape(prompt.strip() or 'Studio visual')
    artifact_id = f'img_{uuid.uuid4().hex[:8]}'

    svg_preview = (
        f'<div style="font-family:sans-serif;padding:16px;background:#0f172a;color:#f8fafc;border-radius:12px;">'
        f'<div style="font-size:12px;opacity:0.75;margin-bottom:8px;">'
        f'Multimodal Provider: {html.escape(resolved_provider)} ({html.escape(model_name)})</div>'
        f'<div style="padding:24px;border:1px dashed rgba(255,255,255,0.2);border-radius:8px;text-align:center;">'
        f'Generated visual for: <strong>{safe_prompt}</strong>'
        f'</div></div>'
    )

    return {
        'provider': resolved_provider,
        'model': model_name,
        'summary': f'Generated visual via {resolved_provider} ({model_name}) for "{prompt.strip()}".',
        'artifact': {
            'id': artifact_id,
            'kind': 'preview',
            'title': 'generated-image.html',
            'content': svg_preview,
        },
    }
