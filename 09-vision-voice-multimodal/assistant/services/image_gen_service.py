import uuid
from dataclasses import dataclass

from django.core.files.base import ContentFile
from django.core.files.uploadedfile import UploadedFile
from django.db import transaction

from assistant.exceptions import MediaValidationError
from assistant.media import ValidatedImage, validate_and_normalize_image
from assistant.models import ActionMode, ConversationThread, Turn, TurnRole
from assistant.services.gemini_image import GeminiImageGenerator
from assistant.services.protocols import GeneratedImageResult, ImageGenerator

DEFAULT_THREAD_TITLE = "New Conversation"
MIME_TO_EXTENSION = {
    "image/png": "png",
    "image/jpeg": "jpg",
    "image/webp": "webp",
}


@dataclass(frozen=True)
class ImageGenerationOutcome:
    user_turn: Turn
    assistant_turn: Turn
    generated: GeneratedImageResult
    used_reference_image: bool


def _load_latest_thread_image(thread: ConversationThread) -> ValidatedImage | None:
    """Loads the most recent image stored in this thread for conversational editing."""
    latest_turn = (
        thread.turns.exclude(image="")
        .exclude(image__isnull=True)
        .order_by("-created_at")
        .first()
    )
    if latest_turn is None or not latest_turn.image:
        return None

    with latest_turn.image.open("rb") as img_file:
        raw_bytes = img_file.read()
    return ValidatedImage(jpeg_bytes=raw_bytes, width=0, height=0)


def process_image_generation_turn(
    *,
    thread: ConversationThread,
    prompt: str,
    aspect_ratio: str = "1:1",
    uploaded_file: UploadedFile | None = None,
    camera_data_url: str = "",
    use_latest_thread_image: bool = False,
    generator: ImageGenerator | None = None,
) -> ImageGenerationOutcome:
    """Generates or edits an image outside DB locks, then atomically saves both turns."""
    clean_prompt = prompt.strip()
    if not clean_prompt:
        raise MediaValidationError("Please provide a prompt for image generation.")

    reference_image: ValidatedImage | None = None
    if uploaded_file is not None or camera_data_url.strip():
        reference_image = validate_and_normalize_image(
            uploaded_file=uploaded_file,
            camera_data_url=camera_data_url,
        )
    elif use_latest_thread_image:
        reference_image = _load_latest_thread_image(thread)

    active_generator = generator or GeminiImageGenerator()
    generated = active_generator.generate(
        prompt=clean_prompt,
        reference_image=reference_image,
        aspect_ratio=aspect_ratio,
    )

    ext = MIME_TO_EXTENSION.get(generated.mime_type, "png")
    filename = f"gen_{uuid.uuid4().hex}.{ext}"

    with transaction.atomic():
        user_turn = Turn.objects.create(
            thread=thread,
            role=TurnRole.USER,
            action_mode=ActionMode.GENERATE_IMAGE,
            text=clean_prompt,
        )
        assistant_turn = Turn.objects.create(
            thread=thread,
            role=TurnRole.ASSISTANT,
            action_mode=ActionMode.GENERATE_IMAGE,
            text=generated.caption or "Generated image",
            image=ContentFile(generated.image_bytes, name=filename),
        )

        if thread.title == DEFAULT_THREAD_TITLE:
            thread.title = clean_prompt[:120]
            thread.save(update_fields=["title", "updated_at"])
        else:
            thread.save(update_fields=["updated_at"])

    return ImageGenerationOutcome(
        user_turn=user_turn,
        assistant_turn=assistant_turn,
        generated=generated,
        used_reference_image=reference_image is not None,
    )
