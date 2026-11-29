# Model Catalog Contract, Routing Precedence & Capability Guardrails

Type: grilling
Status: resolved

## Question

What is the exact contract for `GET /api/models` and `POST /api/chat` across **Cloud** and **Local** `Model Profile` choices, and how should capability mismatches (such as picking a text-only Local model on Food Vision 04, Tool-using Coding 09 / Weather 01 / Sheets 03, or Image Gen 05) be enforced in both UI and backend?

Specifically settle:
1. Exact Cloud provider/model list, Local runtime probing adapters (`Ollama /api/tags`, `OpenAI-compatible /v1/models`), and `30s` cache/offline response shape.
2. Per-turn `model_profile_id` routing precedence over `ENV` defaults (`LLM_PROVIDER`, `LLM_MODEL`), and whether Vision (04) / Image Gen (05) remain decoupled or follow the picker when compatible.
3. Exact UX when an incompatible model is active for a Specialized Agent (disable in dropdown vs. inline warning + 1-click fallback vs. automatic temporary override).

## Answer

Resolved across Rounds 1–2 (`Q1`–`Q9`):

1. **`GET /api/models` Catalog, Probing & Cache Contract**:
   - Returns curated **Cloud** `Model Profile` entries (`Gemini 2.5 Flash`, `Gemini 2.5 Pro`, `Groq Llama 3.3 70B`, `xAI Grok 2`, `OpenAI GPT-4o`) with `available: true | false` computed from server-configured API keys (`available: false` rendered non-selectable with tooltip in UI rather than failing mid-turn).
   - Server-side probes `ENV_LOCAL_LLM_BASE_URL` (supporting Ollama `/api/tags` and OpenAI-compatible `/v1/models` for vLLM / LM Studio) with a ~`1.5s` timeout, cached for `30s` in `django.core.cache` (with `?refresh=true` / `POST /api/models/refresh` to bypass).
   - Always returns HTTP `200` even when the local daemon is down (`local_runtime: { status: "online" | "offline", engine, cached_at }`, empty `local` list when offline) so Cloud models keep working uninterrupted.
   - Local capability inference uses a backend prefix/pattern lookup table (`*-vl*` / `llava*` -> `vision: true, tools: true`; `qwen2.5*` / `llama3.1+` / `mistral*` -> `tools: true`; `deepseek-r1*` -> `reasoning: true, tools: false`), overridable via `ENV_LOCAL_MODEL_OVERRIDES`, with unknown local models defaulting conservatively to `{ tools: false, vision: false, fast: false }`.

2. **Server-Only Secrets & Local Runtime Scope (v1)**:
   - Cloud API keys and `ENV_LOCAL_LLM_BASE_URL` are strictly **server-managed** environment variables in v1. Browser-supplied BYOK keys and custom local URLs are deferred out of scope for v1 to avoid SSRF and client secret handling.

3. **Routing Precedence & Multimodal Coupling (`POST /api/chat`)**:
   - Per-turn `model_profile_id` overrides `ENV` defaults (`LLM_PROVIDER`, `LLM_MODEL` remain fallback when omitted).
   - **Food Vision (04)** uses the selected `Model Profile` when `capabilities.vision === true` (e.g. Gemini 2.5 Flash/Pro, GPT-4o, Grok 2, or local `qwen2.5-vl:7b`).
   - **Image Gen (05)** stays decoupled via `Multimodal Provider` (`IMAGE_PROVIDER`: Gemini Imagen 3 / OpenAI DALL-E 3) for image synthesis; the chat `Model Profile` only orchestrates prompt refinement.
   - Cross-cutting `Capability Toggle`s (`Web Search`, `RAG`, `Voice`) run as deterministic pre-LLM steps (context injection / Whisper transcription before LLM invocation) so `tools: false` local models (`llama3.2:3b`, `deepseek-r1:8b`) remain compatible with RAG, Web Search, and Voice. Only tool-driven `Specialized Agent`s (`Weather 01`, `Email 02`, `Sheets 03`, `Coding 09`) require `tools: true`, and `Food Vision 04` requires `vision: true`.

4. **Capability & Offline Guardrails (UI + Django DRF Boundary)**:
   - **UI**: All models stay visible/clickable in `ModelPickerDropdown` with capability badges (`Tools`, `Vision`, `Fast`, `Reasoning`). Incompatible or offline selections trigger an inline **Guardrail Banner** naming the missing capability plus a 1-click **"Switch to `<fallback>`"** button, disabling `Send` until resolved.
   - **Backend (DRF)**: Never auto-overrides silently. Validates `model_profile_id`, server key availability, `local_runtime` status, and required agent capabilities **synchronously before** streaming, returning standard DRF JSON errors: `400 CAPABILITY_MISMATCH` or `503 LOCAL_RUNTIME_OFFLINE` with `id_correlation` and `suggested_fallback_model_id`.

5. **SSE Streaming Delivery & Failure Envelope (`POST /api/chat`)**:
   - Pre-flight validation errors return synchronous DRF JSON (`400`/`503`).
   - Valid chat requests return `200 text/event-stream` (`StreamingHttpResponse`, `Cache-Control: no-cache`, `X-Accel-Buffering: no`) served via **ASGI (`uvicorn`)** emitting `turn.started`, `token.delta`, optional `artifact.ready`, and `turn.completed`.
   - Mid-stream runtime errors emit `event: turn.failed` (`{ id_correlation, error_class, error_code, message }`) and close cleanly.
