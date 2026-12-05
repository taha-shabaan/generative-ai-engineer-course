# Coding Standards

Judgement-call standards enforced during `/code-review` (mechanical rules are enforced by `eslint.config.js`, `knip.json`, and `backend/agents/checks.py`).

## Event-Driven Architecture

- **Name events as immutable past-tense facts**: Model domain events as things that already happened (`agents.turn.completed`, `agents.thread.deleted`, `agents.guest_sandbox.expired`), never as commands (`RunTurn`, `UpdateQuota`). Keep public event schemas versioned in dedicated contract modules (`backend/agents/events/registry.py`).
- **Keep event payloads self-contained and clean**: Include `event_id`, `event_type`, `occurred_at`, `schema_version`, and `correlation_id` (plus `causation_id` when chaining events). Never serialize ORM models, internal implementation details, or unmasked PII into event payloads.
- **Enforce module boundaries**: Modules communicate across boundaries through published events or explicit public contracts—never by importing another module's internal services, repositories, or database models.
- **Prevent dual-write drift (Transactional Outbox)**: Never publish to a message broker directly inside a request handler or DB transaction. Persist state changes and outbox events in the same database transaction, and relay them asynchronously.
- **Design consumers for at-least-once delivery**: Every event handler must be **idempotent** (deduplicating via `event_id` or an idempotency key) and tolerant of out-of-order delivery. Isolate side effects per consumer, cap retries with backoff, and route poison messages to a Dead Letter Queue (DLQ) rather than blocking the queue.

## Backend (`backend/agents/`)

- **Keep HTTP views thin**: `views.py` handles request parsing, HTTP/SSE framing, and correlation/cookie headers; Turn execution (`turn_runner.py`), quota/identity (`identity.py`), and catalog/capability checks (`model_catalog.py`) live in their own modules and emit domain events rather than invoking downstream side effects inline.
- **Keep `llm_factory.py` focused**: Instantiate `BaseChatModel` and stream completions; keep `Model Profile` capability matching in `model_catalog.py`.
- **Propagate correlation context**: Carry `correlation_id` from the HTTP/SSE boundary through `TurnRunner`, emitted events, and background consumers so cross-module traces remain linkable.
- **Test at the seam**: Test Turn lifecycle, command handlers, and event consumers directly against `TurnRunner`, `commands/`, and handler functions using the transactional outbox (`test_outbox_eventbus.py`, `test_thread_commands.py`)—asserting emitted event contracts, idempotent replay, DLQ completion state, and `ThreadSummary.search_text` updates—reserving `test_chat.py` for DRF HTTP/SSE boundary assertions.

## Frontend (`frontend/src/`)

- **Keep `HubShell.tsx` as layout composition**: Domain state machines (`Visitor Identity`, `Model Profile`, `Thread`/`Turn`, workspace panels, media capture) belong in `src/hooks/*`, talking to the backend only through `src/api/*`.
- **Map DTOs and event envelopes at the adapter seam**: `src/api/*` converts backend `snake_case` DTOs and streamed SSE/WebSocket event payloads into typed `camelCase` domain types (`src/types/domain.ts`).
- **Handle async event state in hooks**: Treat streamed/pushed backend events as eventually consistent—handle `eventId` deduplication, out-of-order guards, and reconnect/resync logic inside `src/hooks/*`, never inside presentational components. Test lazy hydration and concurrent delete/send races at the hook seam (`useThreadTurnController.test.ts`).

## Git hygiene

- Scope commits strictly to the active ticket's directories (`backend/agents/`, `frontend/src/`, `docs/`). Never bundle unrelated apps or mass deletions into a feature commit.
- Keep event schema changes backward-compatible (expand-and-contract: add optional fields or bump `schema_version` before removing old fields) so producers and consumers can deploy independently.