# assistant/tests/test_schemas.py
from django.test import SimpleTestCase
from pydantic import ValidationError

from assistant.schemas import VisionAnalysisCard, VoiceAssistantReply


class SchemaContractTests(SimpleTestCase):
    def test_vision_card_validates_5_fields(self) -> None:
        card = VisionAnalysisCard(
            title="Coffee Desk Setup",
            main_things=[{"name": "Laptop", "detail": "Silver aluminum laptop open on desk"}],
            description="A minimal workspace with a laptop and a ceramic mug.",
            extracted_text=None,
            suggested_follow_ups=["Generate a dark-mode studio version of this desk"],
        )
        self.assertEqual(card.title, "Coffee Desk Setup")
        self.assertEqual(len(card.main_things), 1)

    def test_vision_card_rejects_unexpected_extra_fields(self) -> None:
        with self.assertRaises(ValidationError):
            VisionAnalysisCard(
                title="Desk",
                main_things=[{"name": "Mug", "detail": "White mug"}],
                description="A mug on a desk.",
                suggested_follow_ups=["Zoom in"],
                unexpected_field="should fail",
            )

    def test_voice_reply_validates_language_and_summary(self) -> None:
        reply = VoiceAssistantReply(
            detected_language="ar",
            transcript="إيه اللي في الصورة دي؟",
            spoken_summary="الصورة فيها لابتوب ومج قهوة على مكتب.",
            detailed_answer="الصورة توضح مكتب عمل بسيط يحتوي على لابتوب ومج قهوة.",
            suggested_follow_ups=["تقدر تعدل الإضاءة في الصورة؟"],
        )
        self.assertEqual(reply.detected_language, "ar")
