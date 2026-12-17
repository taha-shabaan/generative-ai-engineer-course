# 09 - Multimodal Vision, Image Generation & Voice Assistant (Django)

<p align="center">
  <img src="../asset/multimodal-assistant-demo.gif" alt="Multimodal Vision, Arabic Image Gen & Bilingual Voice Demo" width="720" />
</p>

<p align="center">
  <a href="../asset/multimodal-assistant-demo.mp4">Watch Full HD Demo Video (MP4)</a>
</p>

A full-stack Django & Django REST Framework web application powered by **Google Gemini** that supports image understanding (vision), AI image generation, and bilingual (`ar` / `en`) voice Q&A with session-persisted history in SQLite.

## Features

- **Vision Understanding (`POST /api/v1/vision/`):** Analyzes uploaded or camera-captured images and returns a validated 5-field `VisionAnalysisCard` (`title`, `main_things`, `description`, `extracted_text`, `suggested_follow_ups`).
- **Image Generation (`POST /api/v1/generate-image/`):** Text-to-image (with automatic Hugging Face `FLUX.1-schnell` fallback via `HF_TOKEN` when Gemini Image quota is unavailable on the Free Tier) and conversational image editing.
- **Bilingual Voice Q&A (`POST /api/v1/voice/`):** Transcribes Arabic or English audio clips, generates a structured `VoiceAssistantReply`, and synthesizes playable WAV audio (with automatic `gTTS` + `ffmpeg` fallback when Gemini TTS is unavailable).
- **Guardrails & Persistence:** Strict Pydantic schema contracts, image/audio validation (`Pillow` + WAV duration caps), daily per-session quotas, and atomic SQLite turn persistence.

## Architecture

```text
09-vision-voice-multimodal/
├── config/                     # Django project settings, URLs, ASGI/WSGI
├── assistant/
│   ├── views.py                # Workspace UI & DRF API endpoints
│   ├── models.py / sessions.py # Session & conversation persistence (SQLite)
│   ├── schemas.py / quotas.py  # Pydantic contracts, Gemini schema helper & quotas
│   ├── services/
│   │   ├── gemini_vision.py    # Vision analysis service
│   │   ├── gemini_image.py     # Image generation service (+ Hugging Face fallback)
│   │   └── gemini_voice.py     # Voice Q&A & TTS service (+ gTTS fallback)
│   ├── templates/assistant/
│   │   └── workspace.html      # Full-stack frontend workspace UI
│   └── tests/                  # 17 unit & API tests
├── requirements.txt
├── .env.example
└── manage.py
```

## Setup & Run

1. Create a virtual environment and install dependencies:
   ```bash
   cd 09-vision-voice-multimodal
   python -m venv venv
   source venv/bin/activate
   pip install -r requirements.txt
   ```
   *(Ensure `ffmpeg` is installed on your system for the voice TTS WAV fallback.)*

2. Configure environment variables:
   ```bash
   cp .env.example .env
   # Set GEMINI_API_KEY, GEMINI_VISION_MODEL, GEMINI_IMAGE_MODEL, and HF_TOKEN (fallback)
   ```

3. Apply migrations and start the development server:
   ```bash
   python manage.py migrate
   python manage.py runserver 127.0.0.1:8000
   ```

4. Run the test suite:
   ```bash
   python manage.py test
   ```
