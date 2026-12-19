# Backend — DDD Bounded-Context Starter Skeleton

This backend is intentionally stripped down to a clean **Domain-Driven Design (DDD)** skeleton so you can implement every layer from scratch while keeping `frontend/` running with sample JSON/SSE responses.

## Bounded Contexts

```text
backend/
├── config/             # Django project settings & root URL routing
├── identity/           # /api/auth/me, /api/auth/oauth, /api/auth/logout
├── conversations/      # /api/chat (SSE), /api/threads, /api/upload, /api/voice/transcribe
├── workspace/          # /api/rag/upload, /api/sheets
├── catalog/            # /api/models, /api/models/refresh
├── manage.py
└── requirements.txt
```

Each bounded context follows the same 4 layers:
- **`domain/`** — Pure Python entities, value objects, domain exceptions, and repository interfaces (no Django imports).
- **`application/`** — Input/output DTOs and use cases orchestrating domain objects and ports.
- **`infrastructure/`** — Concrete adapters (Django ORM persistence, LLM, multimodal, vector store).
- **`interfaces/`** — Thin DRF views and URLs (currently returning contract-accurate sample responses for `frontend/`).

## Suggested Learning Order

1. **`identity`** — Guest/authenticated visitor entity, quota value object, `GetCurrentVisitorUseCase`.
2. **`catalog`** — Model profile & capabilities value objects, `ListModelsUseCase`.
3. **`conversations`** — `Thread` aggregate, `Turn` entity, `StreamChatTurnUseCase`, LLM & multimodal adapters.
4. **`workspace`** — `RagDocument` & `WorkspaceSheet` entities, vector store adapter.

## Run Locally

```bash
./.venv/bin/python backend/manage.py check
./.venv/bin/python backend/manage.py runserver 127.0.0.1:8000
```
