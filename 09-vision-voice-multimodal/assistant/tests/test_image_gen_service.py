import io
import tempfile

from django.core.files.base import ContentFile
from django.test import TestCase, override_settings
from PIL import Image

from assistant.exceptions import AIServiceError
from assistant.media import ValidatedImage
from assistant.models import ActionMode, ConversationThread, Turn, TurnRole
from assistant.services.image_gen_service import process_image_generation_turn
from assistant.services.protocols import GeneratedImageResult


def _make_jpeg_bytes() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (64, 64), color=(10, 80, 160)).save(buf, format="JPEG")
    return buf.getvalue()


class FakeImageGenerator:
    """In-memory fake implementing ImageGenerator for fast, zero-cost tests."""

    def __init__(self, *, should_fail: bool = False) -> None:
        self._should_fail = should_fail
        self.received_reference: ValidatedImage | None = None

    def generate(
        self,
        *,
        prompt: str,
        reference_image: ValidatedImage | None = None,
        aspect_ratio: str = "1:1",
    ) -> GeneratedImageResult:
        self.received_reference = reference_image
        if self._should_fail:
            raise AIServiceError("Simulated image generation failure")
        return GeneratedImageResult(
            image_bytes=_make_jpeg_bytes(),
            mime_type="image/jpeg",
            caption=f"Created for: {prompt}",
        )


class ImageGenerationServiceTests(TestCase):
    def setUp(self) -> None:
        self.thread = ConversationThread.objects.create(session_key="guest-session-456")

    def test_text_to_image_persists_both_turns(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_media:
            with override_settings(MEDIA_ROOT=tmp_media):
                fake = FakeImageGenerator()
                outcome = process_image_generation_turn(
                    thread=self.thread,
                    prompt="A futuristic Cairo skyline at sunset",
                    aspect_ratio="16:9",
                    generator=fake,
                )

                self.assertFalse(outcome.used_reference_image)
                self.assertIsNone(fake.received_reference)
                self.assertEqual(Turn.objects.filter(thread=self.thread).count(), 2)
                self.assertEqual(outcome.assistant_turn.action_mode, ActionMode.GENERATE_IMAGE)
                self.assertTrue(bool(outcome.assistant_turn.image.name))

    def test_conversational_edit_uses_latest_thread_image(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_media:
            with override_settings(MEDIA_ROOT=tmp_media):
                Turn.objects.create(
                    thread=self.thread,
                    role=TurnRole.USER,
                    action_mode=ActionMode.VISION,
                    text="My desk",
                    image=ContentFile(_make_jpeg_bytes(), name="desk.jpg"),
                )

                fake = FakeImageGenerator()
                outcome = process_image_generation_turn(
                    thread=self.thread,
                    prompt="Redesign this desk in dark minimalist studio style",
                    use_latest_thread_image=True,
                    generator=fake,
                )

                self.assertTrue(outcome.used_reference_image)
                self.assertIsNotNone(fake.received_reference)

    def test_upstream_failure_writes_zero_orphan_turns(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_media:
            with override_settings(MEDIA_ROOT=tmp_media):
                with self.assertRaises(AIServiceError):
                    process_image_generation_turn(
                        thread=self.thread,
                        prompt="A glowing robot",
                        generator=FakeImageGenerator(should_fail=True),
                    )

                self.assertEqual(Turn.objects.filter(thread=self.thread).count(), 0)
