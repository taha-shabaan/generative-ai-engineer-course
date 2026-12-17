import logging

from django.conf import settings
from google import genai
from google.genai import errors as genai_errors
from google.genai import types
from pydantic import ValidationError

from assistant.exceptions import AIServiceError
from assistant.media import ValidatedImage
from assistant.schemas import VisionAnalysisCard, gemini_json_schema

logger = logging.getLogger(__name__)

VISION_SYSTEM_INSTRUCTION = (
    "You are a precise multimodal vision assistant. "
    "Analyze the provided image carefully, identify the main objects or elements, "
    "answer the user's question accurately, extract any visible text only if present "
    "(otherwise return null), and suggest 2-3 helpful follow-up actions. "
    "Respond in the same language as the user's prompt (Arabic or English)."
)

DEFAULT_VISION_PROMPT = "Identify the main things in this image and describe it clearly."
REQUEST_TIMEOUT_MS = 30_000


class GeminiVisionAnalyzer:
    """Concrete VisionAnalyzer backed by the official google-genai SDK."""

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
        if not self._api_key:
            raise AIServiceError("GEMINI_API_KEY is not configured.")
        if self._client is None:
            self._client = genai.Client(
                api_key=self._api_key,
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
        return self._client

    def analyze(
        self,
        *,
        image: ValidatedImage,
        user_prompt: str,
        history_summary: str = "",
    ) -> VisionAnalysisCard:
        clean_prompt = user_prompt.strip() or DEFAULT_VISION_PROMPT
        full_prompt = (
            f"Recent conversation context:\n{history_summary}\n\nCurrent request: {clean_prompt}"
            if history_summary.strip()
            else clean_prompt
        )

        image_part = types.Part.from_bytes(
            data=image.jpeg_bytes,
            mime_type=image.mime_type,
        )

        try:
            response = self._get_client().models.generate_content(
                model=self._model_name,
                contents=[image_part, full_prompt],
                config=types.GenerateContentConfig(
                    system_instruction=VISION_SYSTEM_INSTRUCTION,
                    response_mime_type="application/json",
                    response_schema=gemini_json_schema(VisionAnalysisCard),
                    temperature=0.2,
                ),
            )
        except genai_errors.APIError as exc:
            logger.warning("Gemini Vision API error [%s]: %s", exc.code, exc.message)
            raise AIServiceError("Vision service is temporarily unavailable. Please try again.") from exc
        except Exception as exc:
            logger.exception("Unexpected error calling Gemini Vision API.")
            raise AIServiceError("Failed to analyze image due to an unexpected upstream error.") from exc

        return self._parse_card(response)

    @staticmethod
    def _parse_card(response: types.GenerateContentResponse) -> VisionAnalysisCard:
        if isinstance(response.parsed, VisionAnalysisCard):
            return response.parsed

        raw_text = (response.text or "").strip()
        if not raw_text:
            raise AIServiceError("Vision model returned an empty response.")
        try:
            return VisionAnalysisCard.model_validate_json(raw_text)
        except ValidationError as exc:
            logger.warning("Gemini Vision output failed schema validation: %s", exc)
            raise AIServiceError("Vision model returned an invalid structured response.") from exc
