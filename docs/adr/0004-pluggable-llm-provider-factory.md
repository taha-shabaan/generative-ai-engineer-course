# Pluggable LLM Provider Factory (Gemini, Groq, Qwen, Grok, OpenAI, Local Runtimes)

We adopted a centralized LLM Provider Factory pattern across the 9 agents that defaults to Google Gemini (`LLM_PROVIDER` / `LLM_MODEL` env fallback) while allowing per-turn runtime selection via `model_profile_id` across server-configured Cloud providers (Gemini, Groq, Grok/xAI, OpenAI) and discovered Local runtimes (`ENV_LOCAL_LLM_BASE_URL` via Ollama `/api/tags` or OpenAI-compatible `/v1/models` for vLLM / LM Studio, cached 30s).

- **Precedence & Multimodal Alignment**: Per-turn `model_profile_id` overrides env defaults for chat, tool agents, and **Food Vision (04)** whenever the selected `Model Profile` declares `vision: true`; **Image Gen (05)** image synthesis remains decoupled via ADR 0005 (`IMAGE_PROVIDER`).
- **Pre-LLM Capabilities & Guardrails**: Cross-cutting `Capability Toggle`s (`Web Search`, `RAG`, `Voice`) run as deterministic pre-LLM steps so `tools: false` local models remain usable with them, while tool-using agents (`01`, `02`, `03`, `09`) and `Food Vision (04)` enforce strict capability matching at both the UI Guardrail Banner and DRF `POST /api/chat` validation (`400 CAPABILITY_MISMATCH` / `503 LOCAL_RUNTIME_OFFLINE`, zero silent overrides). Server-only keys/URLs apply in v1 (no browser BYOK).

## Considered Options
- **Hardcoded Gemini Calls**: Simple to wire initially, but locks the entire 9-agent suite to Google GenAI and prevents running local/open-source models or alternative providers.
- **Pluggable Factory (Chosen)**: Wraps model instantiation under LangChain's unified `BaseChatModel` interface, parameterized by provider and model name.
