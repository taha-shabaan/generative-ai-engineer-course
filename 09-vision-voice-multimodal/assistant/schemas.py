# assistant/schemas.py
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class MainThingItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(
        min_length=1,
        max_length=80,
        description="Short name of a key object, person, or element in the image.",
    )
    detail: str = Field(
        min_length=1,
        max_length=200,
        description="Concise visual detail (color, state, position, or role).",
    )


class VisionAnalysisCard(BaseModel):
    """5-field structured card returned for Vision Understanding (Feature 01)."""

    model_config = ConfigDict(extra="forbid")

    title: str = Field(
        min_length=1,
        max_length=100,
        description="Short headline summarizing the image.",
    )
    main_things: list[MainThingItem] = Field(
        min_length=1,
        max_length=10,
        description="Primary objects, people, or elements detected in the image.",
    )
    description: str = Field(
        min_length=1,
        max_length=1000,
        description="Clear 2-3 sentence description directly answering the user's prompt.",
    )
    extracted_text: str | None = Field(
        default=None,
        description="Visible text from signs, notes, or documents; null if none exists.",
    )
    suggested_follow_ups: list[str] = Field(
        min_length=1,
        max_length=3,
        description="2-3 short next-step prompts the user can click (e.g., edit or ask more).",
    )


class VoiceAssistantReply(BaseModel):
    """Structured contract for Voice Q&A (Feature 03) — keeps spoken audio concise."""

    model_config = ConfigDict(extra="forbid")

    detected_language: Literal["ar", "en"] = Field(
        description="Detected primary language of the user's voice clip ('ar' or 'en')."
    )
    transcript: str = Field(
        min_length=1,
        description="Clean transcription of what the user said.",
    )
    spoken_summary: str = Field(
        min_length=1,
        max_length=400,
        description="Short, natural 1-3 sentence reply optimized for text-to-speech playback.",
    )
    detailed_answer: str = Field(
        min_length=1,
        description="Full written answer displayed on screen in the conversation thread.",
    )
    suggested_follow_ups: list[str] = Field(
        default_factory=list,
        max_length=3,
        description="Optional short follow-up prompts in the user's detected language.",
    )


def _strip_additional_properties(node: Any) -> Any:
    if isinstance(node, dict):
        return {
            key: _strip_additional_properties(value)
            for key, value in node.items()
            if key != "additionalProperties"
        }
    if isinstance(node, list):
        return [_strip_additional_properties(item) for item in node]
    return node


def gemini_json_schema(model_cls: type[BaseModel]) -> dict[str, Any]:
    """Return JSON schema without additionalProperties, which Gemini API rejects."""
    return _strip_additional_properties(model_cls.model_json_schema())
