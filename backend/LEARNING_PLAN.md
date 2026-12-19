# 30-Day AI-First DDD Backend & Agents Plan (1 Hour / Day)

Build **Models + AI Agents + Live Frontend Chat FIRST**, then layer in persistence, tools, RAG, multimodal, and auth—all inside clean **Domain-Driven Design (DDD)** layers while keeping `frontend/` working at every step.

## Your Daily 60-Minute Routine
- **00–05 min:** Read today's goal and open the exact target file(s).
- **05–45 min:** Write the code yourself (no copy-pasting unless stuck >10 min).
- **45–55 min:** Test it live in `frontend/` or with a unit test / `curl`.
- **55–60 min:** Check off `[x]` below and commit one small commit on `final-project`.

---

## Week 1 — Models (`catalog`) + First Live AI Agent in Frontend (Days 1–7)

- [ ] **Day 1:** Setup & boot — run `make db-up`, `cd frontend && npm ci`, `make migrate`, and confirm `frontend/` loads the stub backend at `http://localhost:5173`.
- [ ] **Day 2:** `catalog/domain/value_objects.py` & `entities.py` — write `ModelCapabilities`, `ModelTier`, `ModelProfile`, and `LocalRuntimeStatus` (pure Python frozen dataclasses).
- [ ] **Day 3:** `catalog/infrastructure/persistence.py` & `application/use_cases.py` — build your cloud model list from `.env` keys (`GOOGLE_API_KEY`, `OPENAI_API_KEY`, `GROQ_API_KEY`, `XAI_API_KEY`) + `ListModelsUseCase`.
- [ ] **Day 4:** `catalog/interfaces/views.py` — replace stubs for `GET /api/models` & `POST /api/models/refresh` (plus optional Ollama probe) and verify the **frontend model picker** shows your real models.
- [ ] **Day 5:** `conversations/infrastructure/llm.py` — build a clean pluggable LLM provider adapter (start with Google Gemini via LangChain) with a simple `stream_reply(prompt, model_id)` generator.
- [ ] **Day 6:** `conversations/application/use_cases.py` — write `StreamChatTurnUseCase` yielding `turn.started` → `token.delta` → `turn.completed` (or `turn.failed`).
- [ ] **Day 7:** `conversations/interfaces/views.py` — wire `POST /api/chat` SSE `StreamingHttpResponse` to `StreamChatTurnUseCase`. **Milestone: Real streaming AI replies live in `frontend/`!**

---

## Week 2 — AI Agent Tools, Memory & Postgres Persistence (Days 8–14)

- [ ] **Day 8:** `conversations/domain/value_objects.py` & `exceptions.py` — define `AgentId`, `TurnRole`, `ChatToggles`, and domain errors (`ThreadNotFound`, `CapabilityMismatch`).
- [ ] **Day 9:** `conversations/domain/entities.py` — build the `Thread` aggregate root and `Turn` entity with title & message-ordering rules.
- [ ] **Day 10:** `conversations/domain/repositories.py` & `infrastructure/persistence.py` — create Django ORM `ThreadModel` / `TurnModel`, `DjangoThreadRepository`, and run migrations.
- [ ] **Day 11:** `conversations/application/use_cases.py` — implement `ListThreads`, `CreateThread`, `GetThread`, `UpdateThread`, `DeleteThread` + wire `ThreadListCreateView` & `ThreadDetailView`.
- [ ] **Day 12:** **Conversation Memory** — feed recent thread turns from `DjangoThreadRepository` into `llm.py` and persist both user & assistant turns inside `StreamChatTurnUseCase`.
- [ ] **Day 13:** **Tool-Calling Agent** — turn your LLM call into a LangChain/LangGraph agent with 1–2 real tools (e.g. Tavily web search gated by `toggles.web_search`, weather/location).
- [ ] **Day 14:** **Review & Catch-up Buffer** — test multi-turn memory, thread rename/pin/delete in `frontend/`, and fix any rough edges.

---

## Week 3 — `workspace` (RAG & Sheets) & Multimodal (Days 15–22)

- [ ] **Day 15:** `conversations/infrastructure/multimodal.py` — implement `POST /api/upload` with file type/size validation and attach uploaded images to vision-capable models.
- [ ] **Day 16:** `conversations/infrastructure/multimodal.py` — implement `POST /api/voice/transcribe` (Whisper/Gemini audio transcription) and test voice input in `frontend/`.
- [ ] **Day 17:** `workspace/domain/` — write `RagDocument`, `WorkspaceSheet`, and `SheetRow` entities + `VectorStorePort` and `SheetRepository` interfaces.
- [ ] **Day 18:** `workspace/infrastructure/vector_store.py` — implement document chunking, embeddings, and similarity search using `pgvector` in local Docker Postgres.
- [ ] **Day 19:** `workspace/application/use_cases.py` & `interfaces/views.py` — implement `IndexRagDocumentUseCase` (`POST /api/rag/upload`).
- [ ] **Day 20:** **Connect RAG to Chat Agent** — when `toggles.rag` is enabled, retrieve top chunks from `VectorStorePort` and inject grounded context into the agent prompt.
- [ ] **Day 21:** `workspace/infrastructure/persistence.py` & `interfaces/views.py` — persist `WorkspaceSheet` in Postgres and wire `GET/PUT /api/sheets`.
- [ ] **Day 22:** **Review & Refactor Day** — write unit tests for `conversations` + `workspace` using in-memory fakes (zero network calls).

---

## Week 4 — `identity` (Auth & Quotas), Observability & Ship (Days 23–30)

- [ ] **Day 23:** `identity/domain/` — write `OwnerType`, `QuotaUsage`, `Visitor` entity, and `VisitorRepository` port.
- [ ] **Day 24:** `identity/infrastructure/persistence.py` & `models.py` — Django ORM visitor model + `DjangoVisitorRepository` + migrations.
- [ ] **Day 25:** `identity/application/use_cases.py` & `interfaces/views.py` — implement guest visitor cookie (`GET /api/auth/me`), quota enforcement, and `POST /api/auth/logout`.
- [ ] **Day 26:** `identity/infrastructure/auth.py` — implement Supabase JWT verification (JWKS/HS256) and wire `SignInWithOAuthUseCase` (`POST /api/auth/oauth`).
- [ ] **Day 27:** **Owner Isolation** — enforce `owner_type` / `owner_id` filtering on threads, RAG documents, and sheets (plus optional guest → user merge).
- [ ] **Day 28:** **Observability & Error Classification** — add `id_correlation`, latency tracking, structured error logs (no secrets!), and `transient` / `permanent` error classes.
- [ ] **Day 29:** **Full End-to-End Test** — run `make test-backend` and `make test-frontend`, click through every feature in `frontend/`, and fix bugs.
- [ ] **Day 30:** **Portfolio Ship Day** — clean up `# TODO:` comments, update `backend/README.md`, and push your self-built AI-first DDD backend to GitHub!
