# assistant/tests/test_voice_service.py
import io
import tempfile
import wave

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings

from assistant.exceptions import AIServiceError
from assistant.media import ValidatedAudio
from assistant.models import ActionMode, ConversationThread, Turn, TurnRole
from assistant.schemas import VoiceAssistantReply
from assistant.services.protocols import SynthesizedAudio
from assistant.services.voice_service import process_voice_turn


def _make_short_wav() -> SimpleUploadedFile:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(16_000)
        wav_file.writeframes(b"\x00\x00" * 16_000)  # 1 second
    return SimpleUploadedFile("question.wav", buf.getvalue(), content_type="audio/wav")


class FakeVoiceResponder:
    def __init__(self, *, should_fail: bool = False) -> None:
        self._should_fail = should_fail

    def respond(
        self,
        *,
        audio: ValidatedAudio,
        history_summary: str = "",
    ) -> VoiceAssistantReply:
        if self._should_fail:
            raise AIServiceError("Simulated voice failure")
        return VoiceAssistantReply(
            detected_language="ar",
            transcript="إيه اللي في الصورة؟",
            spoken_summary="الصورة فيها مكتب عمل منظم وعليه لابتوب.",
            detailed_answer="الصورة تعرض مكتب عمل بسيط يحتوي على لابتوب مفتوح ومج قهوة.",
            suggested_follow_ups=["تقدر تولّد نسخة بإضاءة ليلية؟"],
        )


class FakeSpeechSynthesizer:
    def __init__(self, *, should_fail: bool = False) -> None:
        self._should_fail = should_fail
        self.last_text: str = ""

    def synthesize(self, *, text: str, language: str = "en") -> SynthesizedAudio:
        self.last_text = text
        if self._should_fail:
            raise AIServiceError("Simulated TTS failure")
        return SynthesizedAudio(audio_bytes=_make_short_wav().read(), mime_type="audio/wav")


class VoiceServiceTests(TestCase):
    def setUp(self) -> None:
        self.thread = ConversationThread.objects.create(session_key="guest-session-789")

    def test_voice_turn_persists_transcript_structured_reply_and_tts_audio(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_media:
            with override_settings(MEDIA_ROOT=tmp_media):
                synth = FakeSpeechSynthesizer()
                outcome = process_voice_turn(
                    thread=self.thread,
                    uploaded_audio=_make_short_wav(),
                    responder=FakeVoiceResponder(),
                    synthesizer=synth,
                )

                self.thread.refresh_from_db()
                self.assertEqual(self.thread.title, "إيه اللي في الصورة؟")
                self.assertEqual(Turn.objects.filter(thread=self.thread).count(), 2)
                self.assertEqual(outcome.user_turn.role, TurnRole.USER)
                self.assertEqual(outcome.assistant_turn.action_mode, ActionMode.VOICE)
                self.assertEqual(outcome.reply.detected_language, "ar")
                self.assertEqual(synth.last_text, outcome.reply.spoken_summary)
                self.assertTrue(bool(outcome.user_turn.audio.name))
                self.assertTrue(bool(outcome.assistant_turn.audio.name))

    def test_tts_failure_writes_zero_orphan_turns(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_media:
            with override_settings(MEDIA_ROOT=tmp_media):
                with self.assertRaises(AIServiceError):
                    process_voice_turn(
                        thread=self.thread,
                        uploaded_audio=_make_short_wav(),
                        responder=FakeVoiceResponder(),
                        synthesizer=FakeSpeechSynthesizer(should_fail=True),
                    )

                self.assertEqual(Turn.objects.filter(thread=self.thread).count(), 0)
