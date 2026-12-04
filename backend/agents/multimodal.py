import base64
from collections import OrderedDict
import html
import os
import re
import threading
import uuid
from typing import Any, Protocol, runtime_checkable

from django.conf import settings
import httpx

from agents import storage as media_storage
from agents.models import Attachment, HubUser

_IMAGE_PROVIDER_MODELS: dict[str, str] = {
    'google': 'imagen-3.0-generate-002',
    'openai': 'dall-e-3',
}

_MAX_STORED_ATTACHMENTS = 100


@runtime_checkable
class AttachmentStore(Protocol):
    """Storage seam for staged user-uploaded multimodal attachments."""

    def store(self, filename: str, mime_type: str, raw_bytes: bytes) -> dict[str, Any]:
        """Store an uploaded attachment and return its DTO."""
        ...

    def get(self, attachment_id: str) -> dict[str, Any] | None:
        """Retrieve a previously stored attachment DTO by ID."""
        ...


class InMemoryAttachmentStore:
    """Thread-safe, bounded LRU-FIFO in-memory attachment store."""

    def __init__(self, max_items: int = _MAX_STORED_ATTACHMENTS) -> None:
        self._max_items = max(1, max_items)
        self._lock = threading.Lock()
        self._items: OrderedDict[str, dict[str, Any]] = OrderedDict()

    def store(self, filename: str, mime_type: str, raw_bytes: bytes) -> dict[str, Any]:
        attachment_id = f'att_{uuid.uuid4().hex[:12]}'
        encoded = base64.b64encode(raw_bytes).decode('ascii')
        data_url = f'data:{mime_type};base64,{encoded}'
        return self.store_with_id(
            attachment_id=attachment_id,
            filename=filename,
            mime_type=mime_type,
            raw_bytes=raw_bytes,
            url=data_url,
        )

    def store_with_id(
        self,
        *,
        attachment_id: str,
        filename: str,
        mime_type: str,
        raw_bytes: bytes,
        s3_key: str = '',
        s3_uri: str = '',
        url: str = '',
    ) -> dict[str, Any]:
        record: dict[str, Any] = {
            'id': attachment_id,
            'filename': filename,
            'mime_type': mime_type,
            'size_bytes': len(raw_bytes),
            's3_key': s3_key,
            's3_uri': s3_uri,
            'url': url,
        }
        with self._lock:
            self._items[attachment_id] = record
            while len(self._items) > self._max_items:
                self._items.popitem(last=False)
        return record

    def get(self, attachment_id: str) -> dict[str, Any] | None:
        with self._lock:
            return self._items.get(attachment_id)


_default_attachment_store = InMemoryAttachmentStore()


def _sanitize_s3_filename(filename: str) -> str:
    cleaned = re.sub(r'[^A-Za-z0-9._-]+', '_', (filename or 'file').strip()).strip('._')
    return cleaned[:120] or 'file'


def build_media_s3_key(*parts: str) -> str:
    prefix = str(getattr(settings, 'S3_KEY_PREFIX', 'hub') or 'hub').strip('/')
    clean_parts = [str(p).strip('/') for p in parts if str(p).strip('/')]
    if prefix:
        return '/'.join([prefix, *clean_parts])
    return '/'.join(clean_parts)


def store_uploaded_image(
    filename: str,
    mime_type: str,
    raw_bytes: bytes,
    *,
    owner: HubUser | None = None,
    kind: str = Attachment.KIND_IMAGE,
) -> dict[str, Any]:
    """Store an uploaded attachment via the configured media storage adapter and persist canonical S3 metadata."""
    attachment_id = f'att_{uuid.uuid4().hex[:12]}'
    safe_name = _sanitize_s3_filename(filename or 'upload.png')
    owner_segment = str(owner.id) if owner is not None else 'anonymous'
    s3_key = build_media_s3_key('attachments', owner_segment, f'{attachment_id}_{safe_name}')

    storage = media_storage.get_media_storage()
    s3_uri = storage.put_bytes(key=s3_key, data=raw_bytes, content_type=mime_type)
    presigned_url = storage.generate_presigned_url(s3_uri)

    if owner is not None:
        Attachment.objects.create(
            id=attachment_id,
            owner=owner,
            kind=kind,
            filename=(filename or safe_name)[:255],
            mime_type=mime_type[:128],
            size_bytes=len(raw_bytes),
            s3_key=s3_key,
            s3_uri=s3_uri,
        )
    else:
        _default_attachment_store.store_with_id(
            attachment_id=attachment_id,
            filename=filename,
            mime_type=mime_type,
            raw_bytes=raw_bytes,
            s3_key=s3_key,
            s3_uri=s3_uri,
            url=presigned_url,
        )

    return {
        'id': attachment_id,
        'filename': filename,
        'mime_type': mime_type,
        'size_bytes': len(raw_bytes),
        's3_key': s3_key,
        's3_uri': s3_uri,
        'url': presigned_url,
    }


def store_rag_document(
    *,
    doc: Any,
    owner: HubUser,
    filename: str,
    raw_bytes: bytes,
) -> dict[str, str]:
    """Store an uploaded RAG PDF in S3, persist canonical s3_key/s3_uri, and mint a presigned URL."""
    safe_name = _sanitize_s3_filename(filename or 'document.pdf')
    s3_key = build_media_s3_key('rag', str(owner.id), f'{doc.id}_{safe_name}')
    storage = media_storage.get_media_storage()
    s3_uri = storage.put_bytes(
        key=s3_key,
        data=raw_bytes,
        content_type='application/pdf',
    )
    doc.s3_key = s3_key
    doc.s3_uri = s3_uri
    doc.save(update_fields=['s3_key', 's3_uri'])
    presigned_url = storage.generate_presigned_url(s3_uri)
    return {
        's3_key': s3_key,
        's3_uri': s3_uri,
        'url': presigned_url,
    }


def get_uploaded_attachment(attachment_id: str) -> dict[str, Any] | None:
    """Retrieve an uploaded attachment DTO by ID, minting a fresh presigned URL on-read."""
    att = Attachment.objects.filter(id=attachment_id).first()
    if att is not None:
        key_or_uri = att.s3_uri or att.s3_key
        url = media_storage.get_media_storage().generate_presigned_url(key_or_uri) if key_or_uri else ''
        return {
            'id': att.id,
            'filename': att.filename,
            'mime_type': att.mime_type,
            'size_bytes': att.size_bytes,
            's3_key': att.s3_key,
            's3_uri': att.s3_uri,
            'url': url,
        }
    return _default_attachment_store.get(attachment_id)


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
    model_name = _IMAGE_PROVIDER_MODELS['openai']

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
    model_name = _IMAGE_PROVIDER_MODELS['google']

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
    return provider if provider in _IMAGE_PROVIDER_MODELS else 'google'


def get_image_provider(provider: str | None = None) -> ImageProvider:
    """Instantiate the configured ImageProvider adapter (ADR 0005)."""
    raw_provider = (provider or get_configured_image_provider()).strip().lower()
    resolved = 'google' if raw_provider == 'gemini' else raw_provider
    if resolved == 'openai':
        return OpenAiImageProvider()
    return GoogleImagenProvider()


def _build_image_preview_html(
    *,
    resolved_provider: str,
    model_name: str,
    safe_prompt: str,
    image_src: str | None = None,
) -> str:
    if image_src:
        safe_src = html.escape(image_src, quote=True)
        body = (
            f'<img src="{safe_src}" alt="{safe_prompt}" '
            f'style="max-width:100%;height:auto;border-radius:8px;display:block;margin:0 auto;" />'
        )
    else:
        body = (
            f'<div style="padding:24px;border:1px dashed rgba(255,255,255,0.2);border-radius:8px;text-align:center;">'
            f'API key not configured — preview stub for: <strong>{safe_prompt}</strong>'
            f'</div>'
        )
    return (
        f'<div style="font-family:sans-serif;padding:16px;background:#0f172a;color:#f8fafc;border-radius:12px;">'
        f'<div style="font-size:12px;opacity:0.75;margin-bottom:8px;">'
        f'Multimodal Provider: {html.escape(resolved_provider)} ({html.escape(model_name)})</div>'
        f'{body}</div>'
    )


_MIME_EXTENSIONS: dict[str, str] = {
    'image/png': 'png',
    'image/jpeg': 'jpg',
    'image/webp': 'webp',
    'image/gif': 'gif',
}


def _extract_image_bytes(image_src: str) -> tuple[bytes, str] | None:
    raw = str(image_src or '').strip()
    if not raw:
        return None
    if raw.startswith('data:') and ';base64,' in raw:
        header, b64_payload = raw.split(';base64,', 1)
        mime_type = header[5:].split(';', 1)[0].strip().lower() or 'image/png'
        try:
            return base64.b64decode(b64_payload), mime_type
        except Exception:
            return None
    if raw.startswith(('http://', 'https://')):
        try:
            resp = httpx.get(raw, timeout=30.0)
            resp.raise_for_status()
            mime_type = (resp.headers.get('content-type') or 'image/png').split(';')[0].strip().lower()
            return resp.content, mime_type
        except Exception:
            return None
    return None


def canonicalize_artifact_for_storage(artifact: dict[str, Any]) -> dict[str, Any]:
    """Strip ephemeral presigned URLs and raw data URIs from S3-backed artifacts before DB/checkpoint persistence."""
    cleaned = dict(artifact)
    if cleaned.get('s3_uri') or cleaned.get('s3_key'):
        cleaned.pop('url', None)
        if cleaned.get('kind') == 'preview':
            cleaned['content'] = ''
    return cleaned


def hydrate_artifact_media(artifact: dict[str, Any]) -> dict[str, Any]:
    """Mint a short-lived presigned URL on-read for S3-backed artifacts without mutating stored DB rows."""
    hydrated = dict(artifact)
    key_or_uri = str(hydrated.get('s3_uri') or hydrated.get('s3_key') or '').strip()
    if not key_or_uri:
        return hydrated

    presigned_url = media_storage.get_media_storage().generate_presigned_url(key_or_uri)
    if presigned_url:
        hydrated['url'] = presigned_url
        if hydrated.get('kind') == 'preview':
            hydrated['content'] = _build_image_preview_html(
                resolved_provider=str(hydrated.get('provider') or 'google'),
                model_name=str(hydrated.get('model') or _IMAGE_PROVIDER_MODELS['google']),
                safe_prompt=html.escape(str(hydrated.get('prompt') or 'Studio visual')),
                image_src=presigned_url,
            )
    return hydrated


def generate_image_for_prompt(
    prompt: str,
    provider: str | None = None,
    *,
    image_provider: ImageProvider | None = None,
    thread_id: str | None = None,
) -> dict[str, Any]:
    """
    Generate an image artifact via the configured Multimodal Provider
    (Google Imagen 3 or OpenAI DALL-E 3 per ADR 0005), persisting binary output to S3.
    """
    resolved_adapter = image_provider or get_image_provider(provider)
    resolved_provider = resolved_adapter.provider_name
    model_name = resolved_adapter.model_name
    clean_prompt = prompt.strip() or 'Studio visual'
    safe_prompt = html.escape(clean_prompt)
    artifact_id = f'img_{uuid.uuid4().hex[:8]}'
    image_src = resolved_adapter.generate(clean_prompt)

    artifact: dict[str, Any] = {
        'id': artifact_id,
        'kind': 'preview',
        'title': 'generated-image.html',
        'provider': resolved_provider,
        'model': model_name,
        'prompt': clean_prompt,
    }

    extracted = _extract_image_bytes(image_src) if image_src else None
    if extracted is not None:
        raw_bytes, mime_type = extracted
        ext = _MIME_EXTENSIONS.get(mime_type, 'png')
        s3_key = build_media_s3_key('generated', str(thread_id or 'unscoped'), f'{artifact_id}.{ext}')
        storage = media_storage.get_media_storage()
        s3_uri = storage.put_bytes(key=s3_key, data=raw_bytes, content_type=mime_type)
        artifact['s3_key'] = s3_key
        artifact['s3_uri'] = s3_uri
        artifact['mime_type'] = mime_type
        if isinstance(storage, media_storage.InMemoryMediaStorageAdapter):
            artifact['content'] = _build_image_preview_html(
                resolved_provider=resolved_provider,
                model_name=model_name,
                safe_prompt=safe_prompt,
                image_src=storage.generate_presigned_url(s3_uri),
            )
        else:
            artifact['content'] = ''
    else:
        artifact['content'] = _build_image_preview_html(
            resolved_provider=resolved_provider,
            model_name=model_name,
            safe_prompt=safe_prompt,
            image_src=image_src,
        )

    return {
        'provider': resolved_provider,
        'model': model_name,
        'summary': f'Generated visual via {resolved_provider} ({model_name}) for "{clean_prompt}".',
        'artifact': artifact,
    }
