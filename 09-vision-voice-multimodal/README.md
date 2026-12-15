# 09-vision-voice-multimodal

Vision, voice, and multimodal AI agent with comprehensive capabilities. This branch manages the complete multimodal assistant with vision, voice, and text processing.

## Overview

This branch introduces a comprehensive multimodal AI agent that integrates:

- **Vision**: Image processing and analysis capabilities
- **Voice**: Voice input/output and processing
- **Multimodal**: Combined vision-voice-text processing

The agent manages complex workflows across multiple modalities with centralized configuration and service routing.

## Project Structure

```
09-vision-voice-multimodal/
├── assistant/          # Core assistant logic
│   ├── __init__.py
│   ├── admin.py
│   ├── exceptions.py
│   ├── migrations/   # Database migrations
│   │   └── 0001_initial.py
│   ├── models.py       # Data models
│   ├── quotas.py       # Usage quotas management
│   ├── schemas.py      # Pydantic schemas
│   ├── services/       # AI service integrations
│   │   ├── gemini_image.py
│   │   ├── gemini_vision.py
│   │   └── gemini_voice.py
│   ├── services/__init__.py
│   ├── schemas.py
│   ├── serializers.py
│   └── quotas.py
├── config/             # Configuration files
├── db.sqlite3          # SQLite database
├── manage.py           # Management command script
├── requirements.txt    # Dependencies
├── .env                # Environment variables
└── venv/               # Virtual environment
```

## Setup

### 1. Install dependencies

From the repository root:

```bash
pip install -r requirements.txt
```

### 2. Configure environment variables

Copy `.env.example` to `.env` and fill in your keys:

```bash
# Vision, voice, and multimodal API keys
```

### 3. Run the agent

```bash
python manage.py
```

## Usage

The multimodal assistant supports various input/output combinations including text, image, and voice inputs.

## Commit History

- `cd4c6c06` - [ahead 10] Add manage.py
- `25022797` - upload: add vision-voice-multimodal files and update requirements
- `a71f86f1` - Merge branch '08-google-sheets-automation' into 09-vision-voice-multimodal