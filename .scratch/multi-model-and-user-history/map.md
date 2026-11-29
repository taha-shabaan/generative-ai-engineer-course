# Multi-Model Selection (Cloud & Local) and Per-User Conversation History

Labels: `wayfinder:map`

## Destination

A complete, decision-locked architecture and UX specification—covering [GLOSSARY.md](file:///home/taha/contents/AI/aiEngineering/codes/GLOSSARY.md), ADRs, the Slate dual-theme prototype, and Supabase PostgreSQL + Django (DRF) LLM Factory contracts—for user-selectable Cloud & Local multi-model switching and persistent per-user conversation history prior to Phase 1 implementation.

## Notes

- Domain & Language: [GLOSSARY.md](file:///home/taha/contents/AI/aiEngineering/codes/GLOSSARY.md)
- Existing Architecture Decisions: [0001-react-vite-django-drf-chat-shell.md](file:///home/taha/contents/AI/aiEngineering/codes/docs/adr/0001-react-vite-django-drf-chat-shell.md), [0002-supabase-postgres-persistence.md](file:///home/taha/contents/AI/aiEngineering/codes/docs/adr/0002-supabase-postgres-persistence.md), [0004-pluggable-llm-provider-factory.md](file:///home/taha/contents/AI/aiEngineering/codes/docs/adr/0004-pluggable-llm-provider-factory.md)
- UI Baseline: ChatGPT Slate layout (Dark = Slate, Light = Editorial) in [PrototypeHubPage.tsx](file:///home/taha/contents/AI/aiEngineering/codes/frontend/src/prototype/PrototypeHubPage.tsx)
- Skills to consult per ticket: `grilling`, `domain-modeling`, and `prototype` (for UI tickets)
- Settled Baseline from Charting:
  - Top-left Slate header dropdown grouped into Cloud and Local models with capability badges and per-turn model attribution.
  - Cloud models available by default; Local models discovered via `GET /api/models` probing `ENV_LOCAL_LLM_BASE_URL` with a 30s cache and graceful offline status.
  - Hybrid `Visitor Identity` (`visitor_id` HttpOnly cookie for guests + permanent Google OAuth `user_id` with guest-to-account merge).
  - Chronological ChatGPT-style Thread history per user with Specialized Agent badges, paired 1:1 by `thread_id` with LangGraph `PostgresSaver`.

## Decisions so far

<!-- Index of closed tickets: append one line per resolved ticket with link and gist -->
- [Model Catalog Contract, Routing Precedence & Capability Guardrails](file:///home/taha/contents/AI/aiEngineering/codes/.scratch/multi-model-and-user-history/issues/01-model-catalog-routing-and-compatibility.md): Server-only Cloud (`available` flag) + 30s-cached Local `GET /api/models` probe with capability prefix map, pre-LLM RAG/Search/Voice, `model_profile_id` routing (incl. Food Vision 04 when `vision: true`, Image Gen 05 decoupled), explicit Guardrail Banner + DRF 400/503 pre-flight checks, and ASGI SSE `StreamingHttpResponse` on `POST /api/chat`.
- [Hybrid Visitor Identity, Postgres Thread/Turn Schema & Guest-to-OAuth Merge](file:///home/taha/contents/AI/aiEngineering/codes/.scratch/multi-model-and-user-history/issues/02-visitor-identity-thread-schema-and-merge.md): Dual-layer Supabase Postgres (`hub_users`, `threads`, `turns` + shared `thread_id` with LangGraph `PostgresSaver` and transactional `DELETE` cascade), signed `HttpOnly` `hub_visitor_id` cookie (`15 turns/24h`, `5 threads`, `14-day` TTL), automatic idempotent Guest-to-OAuth merge, Turn-1 title refinement, Postgres sidebar search, and immutable per-`Thread` `Specialized Agent` binding.
- [Slate Prototype for Cloud/Local Model Picker & Per-User Thread History](file:///home/taha/contents/AI/aiEngineering/codes/.scratch/multi-model-and-user-history/issues/03-slate-ui-model-picker-and-history-prototype.md): Validated Dark (`Slate`) / Light (`Editorial`) 3-column prototype in `frontend/src/prototype/` with Cloud/Local Model Picker, Guardrail Banner + disabled `Send`, Guest Sandbox quotas, OAuth merge, immutable agent binding, removed `Always-On Capabilities` sidebar strip, and bottom-right Live Voice card.

## Not yet specified

- All open questions resolved — spec published at [spec.md](file:///home/taha/contents/AI/aiEngineering/codes/.scratch/multi-model-and-user-history/spec.md).

## Out of scope

- Browser-supplied BYOK Cloud API keys and custom user-entered local LLM URLs in v1 (all keys and `ENV_LOCAL_LLM_BASE_URL` remain strictly server-managed).
- Full backend/frontend production implementation of Phase 1–3 (that begins only after this Wayfinder map clears to the Destination).
- Agent-to-agent autonomous swarm orchestration or multi-user shared/collaborative threads.
