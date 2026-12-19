# 30-Day DDD Backend & AI Agents Plan (1 Hour / Day)

A practical, hands-on plan to write your entire `backend/` from scratch using **Domain-Driven Design (DDD)**, **PostgreSQL (`pgvector`)**, **Django/DRF**, **LangChain/LangGraph**, **SSE streaming**, **RAG**, and **multimodal adapters**—while keeping `frontend/` working at every step.

## Your Daily 60-Minute Routine
- **00–05 min:** Read today's goal and open the exact target file(s).
- **05–45 min:** Write the code yourself (no copy-pasting the old `agents/` app unless you're completely stuck for >10 min).
- **45–55 min:** Write/run a test or hit the endpoint with `curl` / `frontend/`.
- **55–60 min:** Check off `[x]` below and commit one small commit on `final-project`.

---

## Week 1 — Foundation & `identity` Context (Days 1–7)

- [ ] **Day 1:** Environment check — run `make db-up`, `cd frontend && npm ci`, `make migrate`, and confirm `frontend/` talks to the stub endpoints.
- [ ] **Day 2:** `identity/domain/value_objects.py` & `exceptions.py` — write frozen dataclasses (`OwnerType`, `QuotaUsage`, `VisitorId`) with validation invariants + pure Python unit tests.
- [ ] **Day 3:** `identity/domain/entities.py` — write `Visitor` entity with quota-check methods (`can_create_thread`, `can_send_turn`) and guest expiration rule.
- [ ] **Day 4:** `identity/domain/repositories.py` & `application/dto.py` — define `VisitorRepository` (`Protocol`) and DTOs for `GetCurrentVisitor`, `SignInWithOAuth`, `Logout`.
- [ ] **Day 5:** `identity/infrastructure/persistence.py` & `models.py` — create Django ORM model + `DjangoVisitorRepository` implementing the port, then `makemigrations identity && migrate`.
- [ ] **Day 6:** `identity/application/use_cases.py` — implement `GetCurrentVisitorUseCase` (guest cookie creation/lookup) and `LogoutUseCase` with unit tests using an in-memory fake repo.
- [ ] **Day 7:** `identity/interfaces/views.py` — replace stubs for `GET /api/auth/me` and `POST /api/auth/logout` with your use cases + verify in browser.

---

## Week 2 — `catalog` Context & OAuth (Days 8–14)

- [ ] **Day 8:** `identity/infrastructure/auth.py` — implement Supabase JWT verification (JWKS/HS256) and wire `SignInWithOAuthUseCase` + `POST /api/auth/oauth`.
- [ ] **Day 9:** `catalog/domain/value_objects.py` & `entities.py` — write `ModelCapabilities`, `ModelTier`, `ModelProfile`, and `LocalRuntimeStatus`.
- [ ] **Day 10:** `catalog/domain/repositories.py` & `application/use_cases.py` — write `ModelCatalogPort`, `ListModelsUseCase`, and `RefreshLocalModelsUseCase`.
- [ ] **Day 11:** `catalog/infrastructure/persistence.py` — configure cloud model catalog (Gemini/OpenAI/Groq/xAI based on env keys) + optional Ollama probe (`ENV_LOCAL_LLM_BASE_URL`).
- [ ] **Day 12:** `catalog/interfaces/views.py` — replace stubs for `GET /api/models` and `POST /api/models/refresh`; verify the frontend model picker loads real models.
- [ ] **Day 13:** **Review & Refactor Day** — write tests for `identity` + `catalog` edge cases (missing API key, offline Ollama, expired guest).
- [ ] **Day 14:** **Rest / Catch-up Buffer** — fix any rough edges or read `docs/adr/0004-pluggable-llm-provider-factory.md`.

---

## Week 3 — `conversations` Context & AI Agent Core (Days 15–22)

- [ ] **Day 15:** `conversations/domain/value_objects.py` & `exceptions.py` — define `AgentId`, `TurnRole`, `ChatToggles`, and domain errors (`ThreadNotFound`, `CapabilityMismatch`).
- [ ] **Day 16:** `conversations/domain/entities.py` — build `Thread` aggregate root and `Turn` entity with ownership checks and title rules.
- [ ] **Day 17:** `conversations/domain/repositories.py` & `infrastructure/persistence.py` — create Django ORM `ThreadModel` / `TurnModel`, `DjangoThreadRepository`, and run migrations.
- [ ] **Day 18:** `conversations/application/use_cases.py` — implement `ListThreads`, `CreateThread`, `GetThread`, `UpdateThread`, `DeleteThread` + wire `ThreadListCreateView` & `ThreadDetailView`.
- [ ] **Day 19:** `conversations/infrastructure/llm.py` — build the pluggable LLM provider factory (starting with Google Gemini via LangChain) with clean streaming generator interface.
- [ ] **Day 20:** `conversations/application/use_cases.py` (`StreamChatTurnUseCase`) — persist user turn, stream `turn.started` → `token.delta` → `turn.completed` (or `turn.failed` with classified error).
- [ ] **Day 21:** `conversations/interfaces/views.py` — wire `POST /api/chat` SSE `StreamingHttpResponse` to `StreamChatTurnUseCase` and chat live in `frontend/`.
- [ ] **Day 22:** **Tool Calling & Memory** — add 1–2 real tools (e.g. web search via Tavily or weather) and thread history windowing inside `conversations/infrastructure/llm.py`.

---

## Week 4 — `workspace` (RAG & Sheets), Multimodal & Polish (Days 23–30)

- [ ] **Day 23:** `conversations/infrastructure/multimodal.py` — implement `POST /api/upload` (validated image/file storage) and `POST /api/voice/transcribe` stub-to-real adapter.
- [ ] **Day 24:** `workspace/domain/` — write `RagDocument`, `WorkspaceSheet`, and `SheetRow` entities + `VectorStorePort` and `SheetRepository` interfaces.
- [ ] **Day 25:** `workspace/infrastructure/vector_store.py` — implement document chunking, embeddings, and similarity search (`pgvector` in local Docker Postgres).
- [ ] **Day 26:** `workspace/application/use_cases.py` & `interfaces/views.py` — implement `IndexRagDocumentUseCase` (`POST /api/rag/upload`) and connect RAG toggle in chat.
- [ ] **Day 27:** `workspace/infrastructure/persistence.py` & `interfaces/views.py` — persist `WorkspaceSheet` in Postgres and wire `GET/PUT /api/sheets`.
- [ ] **Day 28:** **Observability & Error Classification** — add `id_correlation` propagation, structured error logging (no secrets!), and explicit `transient` / `permanent` error handling.
- [ ] **Day 29:** **End-to-End Verification** — run `make test-backend`, test every flow in `frontend/` (guest → chat → tools → RAG → sheets → threads), and fix bugs.
- [ ] **Day 30:** **Portfolio Ship Day** — clean up `# TODO:` comments, update `backend/README.md`, and push your completed self-built DDD backend to GitHub!
