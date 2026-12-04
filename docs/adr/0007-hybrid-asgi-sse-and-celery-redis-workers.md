# Hybrid ASGI SSE Turns, Celery/Redis Workers, and Multi-Currency Budget Caps

We keep Django + DRF (ADR-0001) on **ASGI** (`gunicorn config.asgi:application -k uvicorn_worker.UvicornWorker`) so interactive `Turn`s stream directly via SSE, while adding **Celery + Redis + Celery Beat** (`202 Accepted`, tracked by `GET /api/runs/<run_id>` polling) for slow/scheduled jobs (`RagDocument` ingestion, bulk `email` reports, `PostgresSaver` checkpoint pruning, daily cost rollups, and FX rate refreshes). Every execution creates a Postgres `Run` ledger record backed by DRF burst throttles (`429`) and an atomic Redis per-user plus global **Budget Cap** circuit breaker (`402`), storing and enforcing costs in canonical USD while exposing extensible **USD + EGP** (and future currency) views via cached FX rates with static config fallback.

## Considered Options
- **ASGI SSE for Turns + Celery/Redis for Async/Scheduled Work (Chosen)**: Preserves low-latency chat streaming without WebSocket/Django Channels overhead, prevents HTTP worker starvation on heavy jobs, and gives Redis atomic budget gating.
- **Rewrite API to Django Ninja + `django-allauth`**: Rejected because working DRF endpoints, `Visitor Identity` (`hub_visitor_id` + Supabase Auth), and `Guest Sandbox` quotas are already implemented and tested.
- **Sync-Only HTTP / Celery-for-Everything**: Sync-only fails on heavy PDF/batch email jobs; Celery-for-every-chat adds queue hop latency and requires WebSockets or SSE Redis pub/sub for interactive streaming.

## Consequences
- `$0.00` local `Model Profile`s (`Ollama`) remain exempt from cloud USD `Budget Cap` gates (`402`).
- Split `config/settings/{base,local,prod}.py` validated via `pydantic-settings`, bounded `psycopg` 3 pooling (`prepare_threshold=0` for Supabase pooler), WhiteNoise static assets, Dockerized Railway/Render deployment (`/api/health` + `migrate --noinput && setup_agent_checkpoints`), and mocked CI (`manage.py test`) vs. on-demand `evals/` support this topology.
