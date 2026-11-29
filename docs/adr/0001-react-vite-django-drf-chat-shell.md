# React + Vite Frontend with Python (Django + DRF) Backend and Unified Chat Shell

We chose a decoupled React + Vite SPA frontend talking to a Python **Django + Django REST Framework (DRF)** backend, using a ChatGPT-style unified shell with a composer bar and collapsible right panel. Django + DRF gives us first-class ORM migrations, Django Admin (to inspect `threads`, `turns`, attachments, and guest rate limits), structured API serialization, and faster team velocity—while pairing cleanly with LangGraph (`PostgresSaver` in a dedicated/unmanaged schema). For `POST /api/chat`, Django runs under **ASGI (`uvicorn`)** using synchronous DRF pre-flight validation (`400`/`503` JSON) followed by `StreamingHttpResponse` (`text/event-stream` SSE events) so slow local models stream cleanly without timeouts.

## Considered Options
- **Django + DRF (Chosen)**: Built-in ORM migrations, Django Admin back-office tooling, DRF viewsets/decorators, and direct continuity with existing Django engineering workflows; supports ASGI for LLM SSE streaming when needed.
- **Flask**: Lighter micro-framework with lower initial boilerplate, rejected in favor of Django's built-in admin, auth/session ecosystem, and structured Postgres migration lifecycle.
- **Next.js Full-Stack App Router**: Rejected due to unnecessary Node.js server layer over Python AI orchestration and higher mental overhead for a decoupled portfolio hub.
- **Pure Chat Stream / Multiple Independent Pages**: Rejected because Sheets, RAG document viewers, and Coding artifacts require a unified collapsible workspace panel.
