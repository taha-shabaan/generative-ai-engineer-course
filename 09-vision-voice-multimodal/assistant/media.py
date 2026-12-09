# assistant/media.py
import base64
import binascii
import io
import wave
from dataclasses import dataclass

from django.core.files.uploadedfile import UploadedFile
from PIL import Image, ImageOps, UnidentifiedImageError

from assistant.exceptions import MediaValidationError

# --- Image Guardrails ---
MAX_IMAGE_BYTES = 10 * 1024 * 1024        # 10 MB hard limit
MAX_IMAGE_PIXELS = 25_000_000             # Prevents Pillow decompression bombs (~5000x5000)
MAX_IMAGE_EDGE_PX = 2048                  # Optimal max dimension for fast LLM vision
NORMALIZED_IMAGE_MIME = "image/jpeg"
NORMALIZED_JPEG_QUALITY = 85

# --- Audio Guardrails ---
MAX_AUDIO_BYTES = 6 * 1024 * 1024         # 6 MB ceiling (~60s high-bitrate voice)
MAX_AUDIO_DURATION_SECONDS = 60.0
ALLOWED_AUDIO_MIME_TYPES = frozenset({
    "audio/webm",
    "audio/ogg",
    "audio/wav",
    "audio/x-wav",
    "audio/mp4",
    "audio/mpeg",
})

# Enforce Pillow pixel ceiling globally for this module
Image.MAX_IMAGE_PIXELS = MAX_IMAGE_PIXELS


@dataclass(frozen=True)
class ValidatedImage:
    """Immutable, sanitized JPEG ready for Gemini Vision and Django Storage."""

    jpeg_bytes: bytes
    width: int
    height: int
    mime_type: str = NORMALIZED_IMAGE_MIME


@dataclass(frozen=True)
class ValidatedAudio:
    """Immutable, verified audio clip ready for Gemini multimodal input."""

    audio_bytes: bytes
    mime_type: str
    duration_seconds: float | None = None


def _extract_raw_image_bytes(
    *,
    uploaded_file: UploadedFile | None,
    camera_data_url: str,
) -> bytes:
    if uploaded_file is not None:
        if uploaded_file.size and uploaded_file.size > MAX_IMAGE_BYTES:
            raise MediaValidationError("Image exceeds the 10 MB maximum size limit.")
        raw_bytes = uploaded_file.read(MAX_IMAGE_BYTES + 1)
    elif camera_data_url.strip():
        encoded = camera_data_url.split(",", maxsplit=1)[-1].strip()
        # Base64 expands data by ~4/3; reject oversized strings before decoding
        if len(encoded) > int(MAX_IMAGE_BYTES * 1.4):
            raise MediaValidationError("Captured camera photo exceeds the 10 MB limit.")
        try:
            raw_bytes = base64.b64decode(encoded, validate=True)
        except (binascii.Error, ValueError) as exc:
            raise MediaValidationError("Invalid camera image encoding.") from exc
    else:
        raise MediaValidationError("Provide an uploaded image or a captured camera photo.")

    if not raw_bytes:
        raise MediaValidationError("Image payload is empty.")
    if len(raw_bytes) > MAX_IMAGE_BYTES:
        raise MediaValidationError("Image exceeds the 10 MB maximum size limit.")
    return raw_bytes


def validate_and_normalize_image(
    *,
    uploaded_file: UploadedFile | None = None,
    camera_data_url: str = "",
) -> ValidatedImage:
    """Validates, auto-orients, resizes, and re-encodes an image to clean RGB JPEG."""
    raw_bytes = _extract_raw_image_bytes(
        uploaded_file=uploaded_file,
        camera_data_url=camera_data_url,
    )

    try:
        with Image.open(io.BytesIO(raw_bytes)) as img:
            img = ImageOps.exif_transpose(img)
            rgb = img.convert("RGB")
            rgb.thumbnail((MAX_IMAGE_EDGE_PX, MAX_IMAGE_EDGE_PX), Image.Resampling.LANCZOS)

            output = io.BytesIO()
            rgb.save(output, format="JPEG", quality=NORMALIZED_JPEG_QUALITY, optimize=True)
            jpeg_bytes = output.getvalue()
            width, height = rgb.size
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError) as exc:
        raise MediaValidationError("File is not a valid or safe image.") from exc

    return ValidatedImage(jpeg_bytes=jpeg_bytes, width=width, height=height)


def _has_valid_audio_signature(header: bytes) -> bool:
    """Checks container magic bytes so non-audio files cannot masquerade as audio."""
    return (
        header.startswith(b"\x1a\x45\xdf\xa3")       # WebM / Matroska (Chrome/Firefox mic)
        or header.startswith(b"OggS")                # OGG / Opus
        or (header.startswith(b"RIFF") and header[8:12] == b"WAVE")  # WAV
        or header[4:8] == b"ftyp"                    # MP4 / M4A (Safari mic)
        or header.startswith((b"ID3", b"\xff\xfb", b"\xff\xf3", b"\xff\xf2"))  # MP3
    )


def _measure_wav_duration_seconds(audio_bytes: bytes) -> float | None:
    if not (audio_bytes.startswith(b"RIFF") and audio_bytes[8:12] == b"WAVE"):
        return None
    try:
        with wave.open(io.BytesIO(audio_bytes), "rb") as wav_file:
            frame_rate = wav_file.getframerate()
            if frame_rate <= 0:
                return None
            return wav_file.getnframes() / float(frame_rate)
    except wave.Error as exc:
        raise MediaValidationError("Corrupted WAV audio file.") from exc


def validate_audio_clip(
    *,
    uploaded_audio: UploadedFile,
    reported_duration_seconds: float | None = None,
) -> ValidatedAudio:
    """Validates audio MIME type, magic bytes, file size, and 60-second duration limit."""
    raw_mime = (uploaded_audio.content_type or "").split(";", maxsplit=1)[0].strip().lower()
    if raw_mime not in ALLOWED_AUDIO_MIME_TYPES:
        raise MediaValidationError(f"Unsupported audio format: '{raw_mime or 'unknown'}'.")

    if uploaded_audio.size and uploaded_audio.size > MAX_AUDIO_BYTES:
        raise MediaValidationError("Audio clip exceeds the maximum allowed size.")

    audio_bytes = uploaded_audio.read(MAX_AUDIO_BYTES + 1)
    if len(audio_bytes) < 12:
        raise MediaValidationError("Audio clip is empty or too short.")
    if len(audio_bytes) > MAX_AUDIO_BYTES:
        raise MediaValidationError("Audio clip exceeds the maximum allowed size.")

    if not _has_valid_audio_signature(audio_bytes[:12]):
        raise MediaValidationError("Audio file signature does not match a supported audio format.")

    measured_duration = _measure_wav_duration_seconds(audio_bytes)
    effective_duration = measured_duration if measured_duration is not None else reported_duration_seconds

    if effective_duration is not None and effective_duration > MAX_AUDIO_DURATION_SECONDS:
        raise MediaValidationError(
            f"Voice clip exceeds the {int(MAX_AUDIO_DURATION_SECONDS)}-second limit."
        )

    return ValidatedAudio(
        audio_bytes=audio_bytes,
        mime_type=raw_mime,
        duration_seconds=effective_duration,
    )
