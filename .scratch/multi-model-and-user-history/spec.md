# Multi-Model Selection, Per-User Thread History & Production Hub Spec

**Status:** ready-for-agent  
**Source:** Wayfinder Map (`multi-model-and-user-history`) + Production Frontend Build Plan

---

## Problem Statement

Users of the **9-Agent AI Hub** currently lack a unified, persistent way to switch between Cloud and Local LLM runtimes, track which model produced each response, or maintain chronological conversation history across sessions. Guest visitors have no bounded sandbox with automatic migration when they sign in with Google OAuth, and the validated Slate/Editorial prototype needs to graduate into a production React + Django/DRF ASGI application without losing capability guardrails or per-thread agent integrity.

## Solution

Deliver a production **3-column Slate (Dark) / Editorial (Light) Hub** backed by **Django/DRF ASGI** and **Supabase PostgreSQL**:
- **Cloud & Local Model Picker** powered by `GET /api/models` (server-managed Cloud `Model Profile`s + 30s-cached Local Ollama/OpenAI probe), with capability prefix mapping, explicit Guardrail Banners, and synchronous pre-stream DRF validation (`400 CAPABILITY_MISMATCH`, `503 LOCAL_RUNTIME_OFFLINE`) before opening an ASGI SSE `StreamingHttpResponse`.
- **Per-User Chronological Thread History** (`Pinned`, `Today`, `Previous 7 Days`, Postgres `ILIKE` search, inline rename/pin/delete, immutable per-`Thread` `Specialized Agent` binding, and Turn-1 title refinement) backed by dual-layer Postgres (`hub_users`, `threads`, `turns` + LangGraph `PostgresSaver` transactional `DELETE` cascade).
- **Hybrid Visitor Identity & Guest-to-OAuth Merge** via signed `HttpOnly` `hub_visitor_id` cookie (`15 turns / 24h`, `5 active threads`, `14-day` inactivity TTL) that automatically and idempotently merges into `oauth` ownership upon Google sign-in.
- **Composer & Workspace Polish** including the bottom-right Gemini-style **Live Voice** card (waveform, sample prompts, auto-speak toggle) and collapsible Right Workspace Panel (`03 Sheets`, `07 RAG Docs`, `09 Code`), with the redundant `Always-On Capabilities` strip removed from the left sidebar.

## User Stories

1. As a visitor, I want to open the Hub and immediately see my chronological thread history (`Pinned`, `Today`, `Previous 7 Days`) without logging in, so that I can start experimenting right away.
2. As a visitor, I want my guest session identified by a secure `hub_visitor_id` cookie with a clear `15 turns / 24h` and `5 threads` quota readout, so that I understand my sandbox limits.
3. As a visitor, I want to sign in with Google OAuth and have all my guest threads automatically merged into my OAuth account, so that I never lose prior conversations.
4. As a user, I want to switch between Cloud and Local models from a grouped top-left Model Picker, so that I can choose speed, cost, or local privacy per turn.
5. As a user, I want to click a `Probe` / refresh action on Local models to bypass the 30s cache, so that newly started Ollama/LM Studio/vLLM models appear immediately.
6. As a user, I want unavailable Cloud models (missing server key) or offline Local runtimes to remain visible with clear status badges rather than silently disappearing, so that I know why a model cannot be selected.
7. As a user, I want a Guardrail Banner with a 1-click fallback and disabled `Send` button whenever my selected model lacks `tools` or `vision` required by the active `Specialized Agent`, so that I never hit cryptic mid-stream failures.
8. As a user, I want `Capability Toggle`s (`Web Search`, `RAG`, `Voice`) to run pre-LLM regardless of which model is active, so that core hub features work even on models without tool-calling.
9. As a user, I want Food Vision (`04`) to use my selected `Model Profile` when `vision: true`, while Image Gen (`05`) stays on the configured `Multimodal Provider`, so that each multimodal workflow uses the right engine.
10. As a user, I want each assistant turn to display a stamp of the `Model Profile` and latency that generated it, so that I can compare models inside the same thread.
11. As a user, I want a `Thread`'s `Specialized Agent` to stay locked once Turn 1 is sent, and switching agents to start a new thread, so that LangGraph checkpoint state never corrupts across agents.
12. As a user, I want my new thread's title to preview the first 48 characters of Turn 1 and refine into a 4–6 word summary after completion unless I manually renamed it, so that my sidebar stays organized.
13. As a user, I want to search across thread titles and message contents, pin/unpin threads, rename them inline, and delete them cleanly (purging both ORM rows and LangGraph checkpoints), so that I have full control over my history.
14. As a user, I want a bottom-right Gemini-style Live Voice card with an animated waveform, 1-click sample prompts, and an Auto-Speak toggle, so that voice input feels responsive and discoverable.
15. As a user, I want to toggle between Dark (`Slate`) and Light (`Editorial`) themes with persistence, so that the UI matches my environment.

## Implementation Decisions

### Backend (Django DRF ASGI + Supabase Postgres)
- **Model Catalog (`GET /api/models`)**: Always returns HTTP `200` with `cloud[]` (`available` derived from server env keys; zero browser BYOK in v1), `local[]` (probed from `ENV_LOCAL_LLM_BASE_URL` via Ollama `/api/tags` + OpenAI `/v1/models` with ~1.5s timeout, 30s cache, bypassed by `?refresh=true` / `POST /api/models/refresh`), and `local_runtime` (`status: "online" | "offline"`, `engine`, `cached_at`).
- **Capability Classification**: Prefix map (`*-vl*`/`llava*` -> `vision, tools`; `qwen2.5*`/`llama3.1+`/`mistral*` -> `tools`; `deepseek-r1*` -> `reasoning: true, tools: false`), `ENV_LOCAL_MODEL_OVERRIDES`, unknown defaults `{ tools: false, vision: false, fast: false }`.
- **Chat Streaming & Guardrails (`POST /api/chat`)**: Synchronous pre-flight validation returns `400 CAPABILITY_MISMATCH` or `503 LOCAL_RUNTIME_OFFLINE` with `id_correlation` and `suggested_fallback_model_id` before opening `200 text/event-stream` (`StreamingHttpResponse` under `uvicorn`), emitting `turn.started`, `token.delta`, `artifact.ready`, `turn.completed`, `turn.failed`.
- **Persistence & Identity**: Dual-layer Supabase Postgres (`hub_users`, `threads` sharing `thread_id` UUID PK with LangGraph `PostgresSaver`, `turns` FK `ON DELETE CASCADE`). `DELETE /api/threads/:id` transactionally purges ORM rows and LangGraph `checkpoints` / `checkpoint_blobs` / `checkpoint_writes`. Signed `HttpOnly`, `SameSite=Lax`, `Secure` cookie `hub_visitor_id` (`vis_<uuid>`, 30-day max-age); `Guest Sandbox` capped at `15 turns / 24h` + `5 active threads` (`429 RATE_LIMITED`); `14-day` inactivity TTL cleanup command; idempotent Guest-to-OAuth merge.

### Frontend (React 19 + TypeScript + Vite + Tailwind CSS v4)
- **Validated Prototype Type Shapes** (from `frontend/src/prototype/types.ts`):
```ts
export interface ModelProfile {
  id: string;
  name: string;
  provider: string;
  tier: 'cloud' | 'local';
  runtime?: 'ollama' | 'lmstudio' | 'vllm' | 'cloud';
  available?: boolean;
  capabilities: { tools: boolean; vision: boolean; fast: boolean; reasoning?: boolean };
  contextWindow: string;
  badge?: string;
}

export interface ThreadRecord {
  id: string;
  title: string;
  isTitleCustom?: boolean;
  agentId: AgentId;
  ownerType: AuthMode;
  ownerId: string;
  isPinned: boolean;
  createdAt: string;
  updatedAt: string;
  messages: ChatMessage[];
}

export interface ChatMessage {
  id: string;
  role: 'user' | 'assistant';
  content: string;
  timestamp: string;
  modelId?: string;
  modelName?: string;
  modelTier?: 'cloud' | 'local';
  latencyMs?: number;
}
```
- **Shell & Navigation**: 3-column layout (`288px` left sidebar without the `Always-On Capabilities` strip, center stage with top-left Model Picker + Auth Tier pill + message stream + composer with bottom-right Live Voice card, `390px` collapsible right workspace panel for `03 Sheets`, `07 RAG Docs`, `09 Code`). All DRF DTOs mapped in `src/api/*` adapters with `credentials: 'include'` and `X-Correlation-ID`.

## Testing Decisions

- **Backend Seam**: Test at the **Django DRF HTTP & SSE endpoint boundary** (`/api/models`, `/api/threads`, `/api/chat`, `/api/auth/me`) with real Postgres persistence (`hub_users`, `threads`, `turns`, LangGraph checkpoints) and stubbed external boundaries (local runtime HTTP probe, LLM provider factory, Google OAuth).
- **Frontend Seam**: Test at the **top-level `<HubShell />` / `<App />` network boundary** (mocked `fetch` / MSW for `/api/*` and SSE streams), asserting user-visible behavior (Model Picker switching, Guardrail Banner + disabled `Send`, Guest Sandbox limits & OAuth merge, immutable agent binding, Dark/Light themes, Live Voice card) without testing internal hooks.

## Out of Scope

- Browser-supplied BYOK API keys (server-managed secrets only in v1).
- Multi-agent orchestration within a single `Thread` (agent is immutable per thread).
- Legacy `StateInspectorModal` in production builds (archived with prototype branch).

## Further Notes

- Prototype validated in `frontend/src/prototype/` and verified via `npx tsc --noEmit && npm run build`.
