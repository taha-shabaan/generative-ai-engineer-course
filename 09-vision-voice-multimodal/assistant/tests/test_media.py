# assistant/tests/test_media.py
import io
import wave

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase
from PIL import Image

from assistant.exceptions import MediaValidationError
from assistant.media import validate_and_normalize_image, validate_audio_clip


class MediaGuardrailTests(SimpleTestCase):
    def test_valid_png_is_normalized_to_rgb_jpeg(self) -> None:
        buf = io.BytesIO()
        Image.new("RGBA", (3000, 1500), color=(255, 0, 0, 128)).save(buf, format="PNG")
        upload = SimpleUploadedFile("sample.png", buf.getvalue(), content_type="image/png")

        result = validate_and_normalize_image(uploaded_file=upload)

        self.assertEqual(result.mime_type, "image/jpeg")
        self.assertEqual(result.width, 2048)
        self.assertEqual(result.height, 1024)

    def test_fake_image_bytes_are_rejected(self) -> None:
        bad_file = SimpleUploadedFile("hack.jpg", b"not-a-real-image", content_type="image/jpeg")
        with self.assertRaises(MediaValidationError):
            validate_and_normalize_image(uploaded_file=bad_file)

    def test_wav_over_60_seconds_is_rejected(self) -> None:
        buf = io.BytesIO()
        with wave.open(buf, "wb") as wav_file:
            wav_file.setnchannels(1)
            wav_file.setsampwidth(1)
            wav_file.setframerate(1000)
            wav_file.writeframes(b"\x00" * 61_000)  # 61 seconds

        upload = SimpleUploadedFile("long.wav", buf.getvalue(), content_type="audio/wav")
        with self.assertRaises(MediaValidationError):
            validate_audio_clip(uploaded_audio=upload)
