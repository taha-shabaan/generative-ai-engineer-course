import base64
import logging
import time
from urllib.parse import quote

import requests
from django.conf import settings
from google import genai
from google.genai import errors as genai_errors
from google.genai import types

from assistant.exceptions import AIServiceError, MediaValidationError
from assistant.media import ValidatedImage
from assistant.services.protocols import GeneratedImageResult

logger = logging.getLogger(__name__)

ALLOWED_ASPECT_RATIOS = frozenset({"1:1", "16:9", "9:16", "4:3", "3:4"})
ASPECT_RATIO_DIMENSIONS = {
    "1:1": (1024, 1024),
    "16:9": (1280, 720),
    "9:16": (720, 1280),
    "4:3": (1024, 768),
    "3:4": (768, 1024),
}
IMAGE_REQUEST_TIMEOUT_MS = 60_000  # Image generation takes ~9s; allow safe headroom


class GeminiImageGenerator:
    """Concrete ImageGenerator backed by Gemini 3.1 Flash Image (Nano Banana 2)."""

    def __init__(
        self,
        *,
        api_key: str | None = None,
        model_name: str | None = None,
        hf_token: str | None = None,
        hf_model: str | None = None,
        cf_account_id: str | None = None,
        cf_api_token: str | None = None,
        cf_model: str | None = None,
    ) -> None:
        self._api_key = (api_key if api_key is not None else settings.GEMINI_API_KEY).strip()
        self._model_name = model_name or settings.GEMINI_IMAGE_MODEL
        self._hf_token = (hf_token if hf_token is not None else getattr(settings, "HF_TOKEN", "")).strip()
        self._hf_model = hf_model or getattr(
            settings, "HF_IMAGE_MODEL", "black-forest-labs/FLUX.1-schnell"
        )
        self._cf_account_id = (
            cf_account_id if cf_account_id is not None else getattr(settings, "CLOUDFLARE_ACCOUNT_ID", "")
        ).strip()
        self._cf_api_token = (
            cf_api_token if cf_api_token is not None else getattr(settings, "CLOUDFLARE_API_TOKEN", "")
        ).strip()
        self._cf_model = cf_model or getattr(
            settings, "CLOUDFLARE_IMAGE_MODEL", "@cf/black-forest-labs/flux-1-schnell"
        )
        self._client: genai.Client | None = None

    def _get_client(self) -> genai.Client:
        if not self._api_key:
            raise AIServiceError("GEMINI_API_KEY is not configured.")
        if self._client is None:
            self._client = genai.Client(
                api_key=self._api_key,
                http_options=types.HttpOptions(
                    timeout=IMAGE_REQUEST_TIMEOUT_MS,
                    retry_options=types.HttpRetryOptions(
                        attempts=3,
                        initial_delay=1.0,
                        max_delay=16.0,
                        http_status_codes=[408, 429, 500, 502, 503, 504],
                    ),
                ),
            )
        return self._client

    def generate(
        self,
        *,
        prompt: str,
        reference_image: ValidatedImage | None = None,
        aspect_ratio: str = "1:1",
    ) -> GeneratedImageResult:
        clean_prompt = prompt.strip()
        if not clean_prompt:
            raise MediaValidationError("Please enter a prompt to generate or edit an image.")

        if aspect_ratio not in ALLOWED_ASPECT_RATIOS:
            raise MediaValidationError(
                f"Unsupported aspect ratio '{aspect_ratio}'. Choose from: {sorted(ALLOWED_ASPECT_RATIOS)}."
            )

        contents: list[object] = []
        if reference_image is not None:
            contents.append(
                types.Part.from_bytes(
                    data=reference_image.jpeg_bytes,
                    mime_type=reference_image.mime_type,
                )
            )
        contents.append(clean_prompt)

        try:
            response = self._get_client().models.generate_content(
                model=self._model_name,
                contents=contents,
                config=types.GenerateContentConfig(
                    response_modalities=["TEXT", "IMAGE"],
                    image_config=types.ImageConfig(aspect_ratio=aspect_ratio),
                ),
            )
        except genai_errors.APIError as exc:
            logger.warning("Gemini Image API error [%s]: %s", exc.code, exc.message)
            if reference_image is None:
                return self._generate_with_free_fallbacks(clean_prompt, aspect_ratio)
            raise AIServiceError(
                "Conversational image editing requires an active Gemini Image quota (billing enabled)."
            ) from exc
        except Exception as exc:
            logger.exception("Unexpected error calling Gemini Image API.")
            raise AIServiceError("Failed to generate image due to an unexpected upstream error.") from exc

        return self._extract_image(response)

    def _generate_with_free_fallbacks(self, prompt: str, aspect_ratio: str) -> GeneratedImageResult:
        """Try Cloudflare Workers AI, then Hugging Face, then Pollinations.ai."""
        if (
            self._cf_account_id
            and not self._cf_account_id.startswith("paste_your_")
            and self._cf_api_token
            and not self._cf_api_token.startswith("paste_your_")
        ):
            try:
                return self._generate_with_cloudflare(prompt)
            except Exception as exc:
                logger.warning("Cloudflare Workers AI fallback failed (%s); trying next fallback.", exc)

        if self._hf_token and not self._hf_token.startswith("paste_your_"):
            try:
                return self._generate_with_huggingface(prompt, aspect_ratio)
            except Exception as exc:
                logger.warning("Hugging Face fallback unavailable (%s); trying Pollinations.", exc)

        return self._generate_with_pollinations(prompt, aspect_ratio)

    def _generate_with_cloudflare(self, prompt: str) -> GeneratedImageResult:
        """Free-tier text-to-image via Cloudflare Workers AI (no credit card required)."""
        url = f"https://api.cloudflare.com/client/v4/accounts/{self._cf_account_id}/ai/run/{self._cf_model}"
        headers = {
            "Authorization": f"Bearer {self._cf_api_token}",
            "Content-Type": "application/json",
        }
        resp = requests.post(url, headers=headers, json={"prompt": prompt}, timeout=45)
        resp.raise_for_status()
        content_type = resp.headers.get("content-type", "").split(";")[0].strip().lower()
        if content_type.startswith("image/") and resp.content:
            return GeneratedImageResult(image_bytes=resp.content, mime_type=content_type, caption=prompt)

        data = resp.json()
        b64_img = (data.get("result") or {}).get("image")
        if not b64_img:
            raise ValueError("Missing image data in Cloudflare Workers AI response.")
        img_bytes = base64.b64decode(b64_img)
        mime_type = "image/jpeg" if img_bytes.startswith(b"\xff\xd8") else "image/png"
        return GeneratedImageResult(
            image_bytes=img_bytes,
            mime_type=mime_type,
            caption=prompt,
        )

    def _generate_with_huggingface(self, prompt: str, aspect_ratio: str) -> GeneratedImageResult:
        """Text-to-image fallback via Hugging Face Inference Providers (fal-ai)."""
        width, height = ASPECT_RATIO_DIMENSIONS.get(aspect_ratio, (1024, 1024))
        url = "https://router.huggingface.co/fal-ai/fal-ai/flux/schnell"
        headers = {
            "Authorization": f"Bearer {self._hf_token}",
            "Content-Type": "application/json",
        }
        payload = {
            "prompt": prompt,
            "image_size": {"width": width, "height": height},
        }
        resp = requests.post(url, headers=headers, json=payload, timeout=45)
        resp.raise_for_status()
        data = resp.json()
        image_url = (data.get("images") or [{}])[0].get("url")
        if not image_url:
            raise ValueError("Missing image URL in Hugging Face response.")
        img_resp = requests.get(image_url, timeout=30)
        img_resp.raise_for_status()
        content_type = img_resp.headers.get("content-type", "image/jpeg").split(";")[0].strip().lower()
        return GeneratedImageResult(
            image_bytes=img_resp.content,
            mime_type=content_type if content_type.startswith("image/") else "image/jpeg",
            caption=prompt,
        )

    @staticmethod
    def _generate_with_pollinations(prompt: str, aspect_ratio: str) -> GeneratedImageResult:
        """Free text-to-image fallback via Pollinations.ai with automatic retries."""
        width, height = ASPECT_RATIO_DIMENSIONS.get(aspect_ratio, (1024, 1024))
        attempts = [
            (width, height, 0.0),
            (min(width, 768), min(height, 768), 1.5),
            (min(width, 768), min(height, 768), 2.5),
        ]
        last_exc: Exception | None = None

        for w, h, delay in attempts:
            if delay:
                time.sleep(delay)
            url = f"https://image.pollinations.ai/prompt/{quote(prompt, safe='')}?width={w}&height={h}&nologo=true"
            try:
                resp = requests.get(url, timeout=45)
                resp.raise_for_status()
                content_type = resp.headers.get("content-type", "").split(";")[0].strip().lower()
                if not content_type.startswith("image/") or not resp.content:
                    raise ValueError(f"Unexpected response content-type: {content_type!r}")
                return GeneratedImageResult(
                    image_bytes=resp.content,
                    mime_type=content_type,
                    caption=prompt,
                )
            except Exception as exc:
                last_exc = exc
                logger.warning("Pollinations attempt (%sx%s) failed: %s", w, h, exc)

        logger.warning("All Pollinations retries failed: %s", last_exc)
        raise AIServiceError("Image generation is temporarily unavailable. Please try again.") from last_exc

    @staticmethod
    def _extract_image(response: types.GenerateContentResponse) -> GeneratedImageResult:
        caption_parts: list[str] = []
        image_bytes: bytes | None = None
        mime_type = "image/png"

        for part in response.parts or []:
            if part.text:
                caption_parts.append(part.text.strip())
            elif part.inline_data is not None and part.inline_data.data:
                image_bytes = part.inline_data.data
                mime_type = part.inline_data.mime_type or "image/png"

        if not image_bytes:
            raise AIServiceError("Image model did not return an image. Try rephrasing your prompt.")

        return GeneratedImageResult(
            image_bytes=image_bytes,
            mime_type=mime_type,
            caption=" ".join(caption_parts).strip(),
        )
