import io
import tempfile

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from PIL import Image

from assistant.exceptions import AIServiceError
from assistant.media import ValidatedImage
from assistant.models import ActionMode, ConversationThread, Turn, TurnRole
from assistant.schemas import MainThingItem, VisionAnalysisCard
from assistant.services.vision_service import process_vision_turn


class FakeVisionAnalyzer:
    """In-memory fake implementing VisionAnalyzer for fast, zero-cost tests."""

    def __init__(self, *, should_fail: bool = False) -> None:
        self._should_fail = should_fail
        self.last_prompt: str = ""

    def analyze(
        self,
        *,
        image: ValidatedImage,
        user_prompt: str,
        history_summary: str = "",
    ) -> VisionAnalysisCard:
        self.last_prompt = user_prompt
        if self._should_fail:
            raise AIServiceError("Simulated upstream outage")
        return VisionAnalysisCard(
            title="Minimalist Workspace",
            main_things=[
                MainThingItem(name="Laptop", detail="Open silver laptop on wooden desk"),
            ],
            description="A clean desk setup with a silver laptop.",
            extracted_text=None,
            suggested_follow_ups=["Generate a dark studio version of this desk"],
        )


def _make_sample_png() -> SimpleUploadedFile:
    buf = io.BytesIO()
    Image.new("RGB", (400, 300), color=(30, 120, 200)).save(buf, format="PNG")
    return SimpleUploadedFile("desk.png", buf.getvalue(), content_type="image/png")


class VisionServiceTests(TestCase):
    def setUp(self) -> None:
        self.thread = ConversationThread.objects.create(session_key="guest-session-123")

    def test_vision_turn_persists_user_and_assistant_turns_and_updates_title(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_media:
            with override_settings(MEDIA_ROOT=tmp_media):
                fake = FakeVisionAnalyzer()
                outcome = process_vision_turn(
                    thread=self.thread,
                    user_prompt="What is on this desk?",
                    uploaded_file=_make_sample_png(),
                    analyzer=fake,
                )

                self.thread.refresh_from_db()
                self.assertEqual(self.thread.title, "Minimalist Workspace")
                self.assertEqual(Turn.objects.filter(thread=self.thread).count(), 2)
                self.assertEqual(outcome.user_turn.role, TurnRole.USER)
                self.assertEqual(outcome.assistant_turn.action_mode, ActionMode.VISION)
                self.assertEqual(
                    outcome.assistant_turn.structured_output["title"],
                    "Minimalist Workspace",
                )
                self.assertTrue(bool(outcome.user_turn.image.name))

    def test_upstream_ai_failure_writes_zero_orphan_turns(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_media:
            with override_settings(MEDIA_ROOT=tmp_media):
                failing_analyzer = FakeVisionAnalyzer(should_fail=True)
                with self.assertRaises(AIServiceError):
                    process_vision_turn(
                        thread=self.thread,
                        user_prompt="Describe this",
                        uploaded_file=_make_sample_png(),
                        analyzer=failing_analyzer,
                    )

                self.assertEqual(Turn.objects.filter(thread=self.thread).count(), 0)
