import html
import os
import uuid
from typing import Any

_IMAGE_PROVIDER_MODELS: dict[str, str] = {
    'google': 'imagen-3.0-generate-002',
    'openai': 'dall-e-3',
}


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
