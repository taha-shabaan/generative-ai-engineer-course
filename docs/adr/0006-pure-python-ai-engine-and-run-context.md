# Pure-Python `ai_engine/` Isolation and Ephemeral `Run Context`

We extract LangGraph specialist workflows, prompts, tools, `Capability Toggle` enrichment, and `LLM Provider` routing into a pure-Python `ai_engine/` package with zero Django imports, bridged strictly by Django's `TurnRunner` passing an immutable, ephemeral `Run Context`. Deterministic routing (`registry.py`) dispatches directly by `agent_id` across the 7 `Specialized Agent` slices (`general`, `weather`, `email`, `sheets`, `food`, `image`, `coding`) while enforcing `recursion_limit=15` and `LANGGRAPH_STRICT_MSGPACK=true` on `PostgresSaver` so short-lived decrypted credentials never leak into checkpoints or logs.

## Considered Options
- **Pure-Python `ai_engine/` + Ephemeral `Run Context` (Chosen)**: Keeps agent graphs decoupled from Django ORM/HTTP, allows standalone testing (`evals/`), avoids extra supervisor LLM latency via deterministic `agent_id` routing, and isolates secrets strictly in runtime memory.
- **Keep Orchestration Mixed Inside `backend/agents/`**: Simpler short-term imports, rejected because Django models and request state couple tightly to LangGraph nodes and risk leaking secrets or mutable objects into checkpoints.
- **Supervisor Multi-Agent Graph**: Rejected because the UI explicitly selects the `Specialized Agent`, making an extra supervisor LLM hop unnecessary latency and token cost.

## Consequences
- `ai_engine/` modules must never import `django` or ORM models; persistence, throttling, and OAuth token decryption stay in the Django layer.
- Every `Run` emits correlated `structlog`, LangSmith, and Sentry telemetry keyed by `run_id` through an unconditional key/PII sanitizer (redacting tokens, API keys, and raw GPS coordinates).
