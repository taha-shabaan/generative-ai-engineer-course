# 9-Agent AI Hub — Production Frontend Build Plan (from Prototype)

> **Source Prototype:** [PrototypeHubPage.tsx](file:///home/taha/contents/AI/aiEngineering/codes/frontend/src/prototype/PrototypeHubPage.tsx)  
> **Architecture Decisions:** [0001-react-vite-django-drf-chat-shell.md](file:///home/taha/contents/AI/aiEngineering/codes/docs/adr/0001-react-vite-django-drf-chat-shell.md), [0002-supabase-postgres-persistence.md](file:///home/taha/contents/AI/aiEngineering/codes/docs/adr/0002-supabase-postgres-persistence.md), [0003-pluggable-vector-store-adapter.md](file:///home/taha/contents/AI/aiEngineering/codes/docs/adr/0003-pluggable-vector-store-adapter.md), [0004-pluggable-llm-provider-factory.md](file:///home/taha/contents/AI/aiEngineering/codes/docs/adr/0004-pluggable-llm-provider-factory.md), [0005-pluggable-vision-image-factory.md](file:///home/taha/contents/AI/aiEngineering/codes/docs/adr/0005-pluggable-vision-image-factory.md)  
> **Domain Vocabulary:** [GLOSSARY.md](file:///home/taha/contents/AI/aiEngineering/codes/GLOSSARY.md)  
> **Active Spec Map:** [map.md](file:///home/taha/contents/AI/aiEngineering/codes/.scratch/multi-model-and-user-history/map.md)

---

## 1. Objective & Design Baseline

Graduate the validated **ChatGPT Slate shell** from `frontend/src/prototype/` into a production **React 19 + TypeScript + Vite + Tailwind CSS v4** application backed by **Django + Django REST Framework (DRF)** (`credentials: 'include'`).

Locked visual & UX baseline carried forward from the prototype:
- **Themes**: Dual theme switcher in [themes.ts](file:///home/taha/contents/AI/aiEngineering/codes/frontend/src/prototype/themes.ts) — **Dark Mode (`Slate`: `#212121` / `#171717` / `#2F2F2F`)** and **Light Mode (`Editorial`: `#FAF9F6` / `#F3F1EC` / `#1C1917`)**, persisted via `localStorage` and `?theme=` URL query param.
- **3-Column Shell**:
  1. **Left Sidebar (`288px`)**: Chronological Per-User Thread History (`Pinned`, `Today`, `Previous 7 Days`), thread search, inline rename, pin/unpin, delete, `+ New chat`, Always-On Capability toggles (`06 AI Voice`, `07 RAG Docs`, `08 Web Search`), and `Visitor Identity` footer.
  2. **Center Stage**: Top-left Cloud/Local **Model Picker**, Auth Tier pill (`Public Visitor` ↔ `Google OAuth`), active thread message stream with **per-turn model attribution**, Capability/Gating banners, and Composer bar (`+` Specialized Agent menu, attachments, `Web Search`, `RAG`, `Speak`, `Mic`, `Send`).
  3. **Right Collapsible Workspace Panel (`390px`)**: Dedicated tabs for **03 Sheets**, **07 RAG Docs**, and **09 Code / Live Preview**.

---

## 2. Prototype-to-Production Target File Architecture

Reorganize `frontend/src/` cleanly by feature and responsibility before removing `src/prototype/` onto a throwaway archive branch (per [prototype/SKILL.md](file:///home/taha/.agents/skills/prototype/SKILL.md)):

```text
frontend/
├── index.html                          # SEO + Open Graph preview tags for portfolio sharing
├── vite.config.ts                      # Dev proxy (/api -> Django http://127.0.0.1:8000)
└── src/
    ├── main.tsx                        # Mounts <App /> (replaces direct PrototypeHubPage mount)
    ├── App.tsx                         # Top-level providers, error boundary & <HubShell />
    ├── config/
    │   ├── agents.ts                   # SPECIALIZED_AGENTS metadata (from mockData.ts)
    │   ├── env.ts                      # Typed import.meta.env reader (VITE_API_BASE_URL, etc.)
    │   └── themes.ts                   # Ported Dark Slate + Light Editorial theme tokens
    ├── types/
    │   ├── domain.ts                   # Glossary types: ModelProfile, ThreadRecord, Turn, Attachment
    │   └── api.ts                      # Typed Django DRF request/response DTOs + normalized ApiError
    ├── api/
    │   ├── client.ts                   # Fetch wrapper (credentials: 'include', X-Correlation-ID, CSRF/error classification)
    │   ├── auth.ts                     # GET /api/auth/me, Google OAuth flow, logout, guest merge status
    │   ├── models.ts                   # GET /api/models (Cloud + probed Local runtimes + cache metadata)
    │   ├── threads.ts                  # GET/POST /api/threads, PATCH/DELETE /api/threads/:id
    │   ├── chat.ts                     # POST /api/chat (+ optional SSE reader if enabled)
    │   └── uploads.ts                  # POST /api/upload, POST /api/rag/upload, POST /api/voice/transcribe
    ├── state/
    │   ├── useHubStore.tsx             # Normalized threads, activeThreadId, activeModelId, pending attachments
    │   └── useLocalStorageTheme.ts     # Theme persistence & URL param sync
    ├── components/
    │   ├── layout/
    │   │   ├── HubShell.tsx            # Responsive 3-column layout + mobile drawer + toast host
    │   │   └── TopHeader.tsx           # Mobile menu, ModelPicker, active thread pill, Theme/Auth/Workspace buttons
    │   ├── sidebar/
    │   │   ├── SidebarThreadList.tsx   # Ported from prototype; wired to /api/threads CRUD & live search
    │   │   └── VisitorIdentityFooter.tsx
    │   ├── models/
    │   │   ├── ModelPickerDropdown.tsx # Cloud/Local grouped selector + real /api/models refresh probe
    │   │   └── GuardrailBanner.tsx     # Inline compatibility (Tools/Vision) + offline runtime recovery
    │   ├── chat/
    │   │   ├── MessageStream.tsx       # Virtual/scrollable thread feed + empty state + loading status
    │   │   ├── AssistantMessage.tsx    # Per-turn ModelProfile badge, latency pill & MessageCards
    │   │   ├── MessageCards.tsx        # Weather, Email, Nutrition, Generated Image, Artifact buttons
    │   │   ├── GatingBanner.tsx        # Google OAuth sign-in / Safe Demo Sandbox unlock card
    │   │   └── ComposerBar.tsx         # + Agent Menu, capability pills, GPS toggle, real file/mic inputs
    │   └── workspace/
    │       ├── WorkspacePanel.tsx      # 03 Sheets, 07 RAG Docs, 09 Code tabs
    │       ├── SheetsTab.tsx           # Live editable Sheet rows synced with Google Sheets OAuth/Sandbox
    │       ├── RagDocsTab.tsx          # Real PDF multipart upload + document active/muted toggles
    │       └── CodeArtifactsTab.tsx    # Multi-file syntax/monospace viewer + sandboxed HTML/React preview
```

### What Gets Replaced vs. Ported Directly

| Prototype File | Keep / Refactor / Drop | Notes |
|---|---|---|
| [themes.ts](file:///home/taha/contents/AI/aiEngineering/codes/frontend/src/prototype/themes.ts) | **Port directly** | Tokens for Dark (`Slate`) and Light (`Editorial`) already verified. |
| [ModelPickerDropdown.tsx](file:///home/taha/contents/AI/aiEngineering/codes/frontend/src/prototype/ModelPickerDropdown.tsx) | **Refactor** | Remove `"Sim Offline"` mock toggle; bind `"Probe"` to real `GET /api/models?refresh=true`. |
| [SidebarThreadList.tsx](file:///home/taha/contents/AI/aiEngineering/codes/frontend/src/prototype/SidebarThreadList.tsx) | **Refactor** | Wire `Rename`, `Pin`, `Delete`, `+ New chat` to `/api/threads` with optimistic updates + rollback. |
| [MessageCards.tsx](file:///home/taha/contents/AI/aiEngineering/codes/frontend/src/prototype/MessageCards.tsx) | **Refactor** | Replace [MockVisuals.tsx](file:///home/taha/contents/AI/aiEngineering/codes/frontend/src/prototype/MockVisuals.tsx) SVGs with real uploaded thumbnail URLs & generated `<img />` URLs; keep fallback skeleton states. |
| [WorkspacePanel.tsx](file:///home/taha/contents/AI/aiEngineering/codes/frontend/src/prototype/WorkspacePanel.tsx) | **Split & Wire** | Split into 3 tab components; replace `handleUploadMockPdf` and `CODE_ARTIFACTS` constants with real turn `artifacts[]`. |
| [StateInspectorModal.tsx](file:///home/taha/contents/AI/aiEngineering/codes/frontend/src/prototype/StateInspectorModal.tsx) | **Drop from production** | Keep dev-only contract debugging optional or archive with prototype branch. |
| [mockData.ts](file:///home/taha/contents/AI/aiEngineering/codes/frontend/src/prototype/mockData.ts) | **Split** | Extract `SPECIALIZED_AGENTS` to `src/config/agents.ts`; delete `INITIAL_THREAD_RECORDS`, `MODEL_CATALOG`, mock sheet/RAG arrays. |

---

## 3. Django (DRF) Backend API Contracts Required by Frontend

> **Dependency Note:** Final field constraints and capability-mismatch rules depend on resolving Wayfinder frontier tickets [01-model-catalog-routing-and-compatibility.md](file:///home/taha/contents/AI/aiEngineering/codes/.scratch/multi-model-and-user-history/issues/01-model-catalog-routing-and-compatibility.md) and [02-visitor-identity-thread-schema-and-merge.md](file:///home/taha/contents/AI/aiEngineering/codes/.scratch/multi-model-and-user-history/issues/02-visitor-identity-thread-schema-and-merge.md). Keep all DTO mapping inside `src/api/*` adapters so schema tweaks stay isolated.

1. **`GET /api/auth/me`**: Returns `{ identity: { type: 'visitor' | 'oauth', id, email?, remaining_free_turns, sandbox_unlocked }, pending_guest_threads_to_merge }`.
2. **`GET /api/models`** (`?refresh=1` optional): Returns `{ cloud: ModelProfile[], local: ModelProfile[], local_runtime: { status: 'online' | 'offline', base_url_configured: boolean, cached_seconds_remaining: number } }`.
3. **`GET /api/threads` & `POST /api/threads`**: Lists chronological `ThreadRecord[]` scoped to the signed `visitor_id` cookie or OAuth `user_id`; supports search query `?q=`.
4. **`PATCH /api/threads/:id` & `DELETE /api/threads/:id`**: Persists `title`, `is_pinned`, or cascades delete across Django `threads`/`turns` tables and LangGraph checkpoints.
5. **`POST /api/chat`**:
   - Request: `{ thread_id, agent_id, model_profile_id, toggles: { rag, webSearch, voiceAutoSpeak }, attachment_ids, location, sandbox_mode, message }`
   - Response: `{ turn: Turn, thread_title?, artifacts?, quota?: { remaining } }` (with correlation header `X-Correlation-ID`).
6. **`POST /api/upload` & `POST /api/rag/upload` & `POST /api/voice/transcribe`**: Multipart `FormData` upload endpoints returning `{ attachment_id, preview_url }` or `{ transcript }`.

---

## 4. Phased Implementation Checklist

### Phase 0 — Environment, Vite Proxy & Base Tooling
- [ ] Add `frontend/vite.config.ts` dev proxy forwarding `/api` → `http://127.0.0.1:8000` (with cookie forwarding).
- [ ] Add typed `src/config/env.ts` validating `VITE_API_BASE_URL` and optional feature flags (`VITE_ENABLE_AUDIO_TTS`).
- [ ] Add `eslint` / `vitest` / `@testing-library/react` dev dependencies for unit & component smoke tests.
- [ ] Configure [index.html](file:///home/taha/contents/AI/aiEngineering/codes/frontend/index.html) title, favicon, and Open Graph metadata for public portfolio links.

### Phase 1 — Typed Domain Models & API Client (`src/types/` & `src/api/`)
- [ ] Define strict runtime interfaces in `src/types/domain.ts` and `src/types/api.ts` (zero `any` types).
- [ ] Build `src/api/client.ts` attaching `credentials: 'include'`, `X-Correlation-ID` (UUID per request), timeout classification (`transient` network/503 vs `permanent` 4xx), and typed error parsing.
- [ ] Implement `src/api/models.ts`, `threads.ts`, `chat.ts`, `auth.ts`, `uploads.ts`.

### Phase 2 — Hybrid Visitor Identity & Thread History Sidebar (`src/components/sidebar/`)
- [ ] Bootstrap app state by calling `GET /api/auth/me` and `GET /api/threads` in parallel on mount.
- [ ] Implement Google OAuth redirect/popup completion handler and handle **guest-to-OAuth thread merge** toast + thread list refresh.
- [ ] Wire `SidebarThreadList`: real debounced search, **Pinned / Today / Previous 7 Days** bucketing by `updated_at` timestamp, optimistic **Pin**, **Rename**, **Delete**, and **`+ New chat`**.

### Phase 3 — Cloud / Local Model Picker & Guardrails (`src/components/models/`)
- [ ] Populate [ModelPickerDropdown.tsx](file:///home/taha/contents/AI/aiEngineering/codes/frontend/src/prototype/ModelPickerDropdown.tsx) live from `GET /api/models`.
- [ ] Display explicit **Offline** banner when `local_runtime.status === 'offline'` and allow one-click **Probe** refresh or Cloud fallback.
- [ ] Wire `GuardrailBanner` to check `activeModel.capabilities` (`tools`, `vision`) against `SPECIALIZED_AGENTS` + attached images, providing 1-click switch to the closest compatible Cloud/Local model.

### Phase 4 — Multimodal Chat Stage & Composer (`src/components/chat/`)
- [ ] Implement **Weather (01)** real `navigator.geolocation.getCurrentPosition()` permission handling with graceful Cairo/manual fallback when denied.
- [ ] Implement **Food Vision (04)** real `<input type="file" accept="image/*" />` upload via `POST /api/upload` with image preview chip.
- [ ] Implement **AI Voice (06)** real browser `MediaRecorder` audio capture -> `POST /api/voice/transcribe` -> editable transcript in composer, plus optional browser `SpeechSynthesis` or audio URL playback when `Speak` is ON.
- [ ] Render **per-turn attribution** (`modelProfileId`, `Cloud` vs `Local` engine badge, `latencyMs`) from persisted `turns` cleanly in both Dark (`Slate`) and Light (`Editorial`) modes.

### Phase 5 — Right Workspace Panel (`src/components/workspace/`)
- [ ] Wire **03 Sheets**: read/edit active Google Sheet rows (real OAuth mode) or Demo Sandbox sheet rows; save edits back via API or agent tool turn.
- [ ] Wire **07 RAG Docs**: upload real PDFs via `POST /api/rag/upload`, show chunk indexing status, and toggle active document IDs passed in `attachment_ids`.
- [ ] Wire **09 Code**: bind `CodeArtifactsTab` dynamically to `turn.artifacts` (`code` files + safe sandboxed `iframe` preview for `preview://` artifacts) instead of hardcoded sample snippets.

### Phase 6 — Quality Gate, Accessibility & Prototype Archival
- [ ] Keyboard & screen-reader pass: Escape closes popovers/drawers, focus trap in mobile sidebar, accessible `aria-label`s on icon-only buttons.
- [ ] Responsive verification across desktop (`>=1280px` 3-column), tablet (`768px` drawer + overlay), and mobile (`375px`).
- [ ] Add Vitest unit tests covering:
  - Compatibility checker (`getCompatibilityIssue` for Tools & Vision)
  - Thread bucketing (`Pinned`, `Today`, `Previous 7 Days`)
  - Optimistic rename/delete error rollback & API error classification.
- [ ] Verify production bundle (`npx tsc --noEmit && npm run build`) cleanly excludes all mock/prototype fixtures.
- [ ] Archive `frontend/src/prototype/` and `.scratch/` throwaway artifacts onto a dedicated reference branch before merging production frontend to `main`.

---

## 5. Verification Gates

Before marking frontend production complete:
1. `cd frontend && npx tsc --noEmit` → exit `0`.
2. `cd frontend && npm run build` → clean production chunk with zero prototype imports.
3. End-to-end manual walkthrough against running Django (`manage.py runserver`) on both `?theme=dark` and `?theme=light`:
   - Send Cloud turn (`Gemini 2.5 Flash`) → reload page → verify turn + model stamp persist from Postgres.
   - Switch mid-thread to Local (`Ollama`) → verify second turn stamps local model while first keeps Cloud stamp.
   - Trigger capability mismatch guardrail → click 1-click fallback → verify successful send.
   - Sign in with Google as Public Visitor → verify guest threads merge cleanly into OAuth history.
