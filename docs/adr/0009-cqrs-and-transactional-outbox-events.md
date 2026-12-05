---
status: accepted
---

# Logical CQRS and Postgres Transactional Outbox for Event-Driven Backend

We adopt **Selective Logical CQRS** paired with a **PostgreSQL Transactional Outbox** and **Celery/Redis fan-out** inside `backend/agents/` (`commands/`, `queries/`, `events/`) while preserving pure-Python `backend/ai_engine/` (`ADR-0006`), Supabase PostgreSQL persistence (`ADR-0002`), and direct ASGI SSE streaming for interactive `Turn`s (`ADR-0007`). Write-heavy and side-effect-heavy domains (`Thread`/`Turn`/`Run`, `RagDocument` ingest, bulk `email`, `Budget Cap` accounting, and S3/checkpoint cleanup) execute through explicit Commands that atomically persist domain state alongside Pydantic-validated, sanitized `Domain Event`s (`{domain}.{entity}.{past_tense_verb}`) in an `OutboxEvent` table, while `Visitor Identity` auth, OAuth handshakes, and `/api/health` remain simple synchronous endpoints.

## Considered Options

- **Logical CQRS + Postgres Transactional Outbox + Celery/Redis (Chosen)**: Eliminates dual-write bugs without adding new infrastructure beyond `ADR-0007`, keeps a swappable `EventBus` port (allowing future Redis Streams or Kafka adoption), and lets `views.py` migrate slice-by-slice via Strangler Fig.
- **Full Event Sourcing**: Rejected because replacing relational `Thread`/`Turn`/`Run` tables with an append-only event store conflicts with `ADR-0002`, complicates migrations/debugging, and is unnecessary when relational write models already work.
- **Dedicated Broker (Kafka / Redpanda / RabbitMQ)**: Rejected for current deployment topology (Railway/Render + Docker Compose) due to operational overhead when PostgreSQL + Redis + Celery already provide durable outbox storage and worker fan-out.
- **Fully Async Chat (`202` + Redis Pub/Sub SSE)**: Rejected because it reopens `ADR-0007` and adds queue-hop latency to interactive time-to-first-token; keeping ASGI SSE inside `ExecuteTurnCommand` and emitting post-turn `Domain Event`s achieves decoupling without hurting chat latency.

## Consequences

- **Explicit Consistency Split**: Active `Thread` detail + `Turn` list, `GET /api/runs/<run_id>`, and the atomic Redis `Budget Cap` gate (`402`) remain strongly consistent. Heavy derived views (`ThreadSummaryProjection` search vectors/counts/snippets, `DailyCostRollup`, append-only `AuditEvent` logs, and S3 cleanup on `agents.thread.deleted`) are updated asynchronously by event consumers; `ThreadSummaryProjection` headers (`title`, `is_pinned`, create/delete) update synchronously in the Command transaction to eliminate sidebar flicker, backed by `manage.py rebuild_read_models`.
- **Reliable At-Least-Once Delivery**: `OutboxEvent` rows are dispatched via a `transaction.on_commit` fast path plus a 15-second Celery Beat sweeper (`SELECT ... FOR UPDATE SKIP LOCKED`, bounded batches, 30-day retention pruning). Every consumer enforces transaction-scoped idempotency via `ProcessedEvent(event_id, consumer_name)`, guards against out-of-order delivery with monotonic `occurred_at` / `aggregate_version` checks, and routes exhausted `transient` (max 3 exponential-backoff + jitter retries) or `permanent` failures to `DeadLetterEvent` with `manage.py replay_dlq`.
- **Strict Event Hygiene**: Every `Domain Event` carries `event_id`, `event_type`, `schema_version`, `aggregate_type`, `aggregate_id`, `id_correlation`, and UTC `occurred_at`, validated via Pydantic and run through `observability.sanitize_payload()` before persistence so tokens, passwords, and raw GPS coordinates never enter the outbox.
- **Test Ergonomics**: Because Django `TestCase` rolls back uncommitted transactions, the `EventBus` port exposes an explicit eager-dispatch test mode alongside `captureOnCommitCallbacks` verification.
