# Django Multi-Agent Production Architecture (Full Conversation Export)

This document captures our complete progression from building a production-ready Flask + LangChain API to migrating the entire backend to **production-ready Django 5.2 LTS** for a 9-agent LangChain/LangGraph hub, complete with cost controls, observability, and an interactive throwaway state simulator.

---

## Part 1: Foundational API & Localhost Workflow (Initial Flask Blueprint)

* **Golden Rule:** Never mix web server logic with AI logic, and never run a framework's built-in dev server in production.
* **Core Separation:** Isolate LangChain agent code from HTTP routes, load secrets via `.env` (never committed to Git), pin dependencies in `requirements.txt`, expose a `/health` readiness endpoint, and validate all incoming JSON payloads.
* **AI Server Tuning:** Because LLM calls are I/O-bound and multi-step agents can exceed default 30-second timeouts, production workers must be tuned for concurrency and higher timeouts (e.g., `--timeout 120`).
* **Day 2 Operations:**
  * Turn on **LangSmith** tracing (`LANGSMITH_TRACING=true`, `LANGSMITH_API_KEY`, `LANGSMITH_PROJECT`) for token counts, latency, and step-by-step tool inspection.
  * Add **Sentry** for exception alerting and automated uptime checks on `/health`.
  * Run automated `pytest` suites in CI (GitHub Actions) before merging to `main`.

---

## Part 2: Passing User GPS Location to the Agent

User coordinates flow through three layers: **Browser (`navigator.geolocation`) → Backend API → LangChain Agent**.

1. **Frontend:** Request coordinates via `navigator.geolocation.getCurrentPosition`, round to 3–4 decimal places (`toFixed(4)` for privacy), and send `{ message, location: { lat, lon } }` to `/api/chat`. *(Requires HTTPS in production or `http://localhost` locally.)*
2. **Backend Validation:** Strictly validate `-90 <= lat <= 90` and `-180 <= lon <= 180` before passing to the agent.
3. **Agent Prompt Injection:** Inject coordinates into the system prompt/runtime context so the agent automatically knows the user's location (or politely asks for a city if GPS was denied).
4. **Privacy:** Avoid logging raw GPS coordinates in plain server logs.

---

## Part 3: Multi-Agent Patterns & Core Django Principles

### Multi-Agent Pattern Comparison

| Pattern | How It Works | Best For | Tradeoff |
| :--- | :--- | :--- | :--- |
| **Subagents (Supervisor)** | Central supervisor calls specialized subagents wrapped as tools | Multi-domain hubs needing context isolation and parallel tool calls | Extra supervisor LLM call per turn |
| **Explicit Router** | Deterministic router (or UI mode pill) sends directly to one specialist | Fast, predictable routing with lowest token cost | Less flexible for hybrid tasks |
| **Handoffs** | Agents transfer full conversation control mid-thread | Sequential workflows (e.g., Triage → Sales → Billing) | Sequential only; growing history cost |
| **Skills** | One agent dynamically loads domain instructions on demand | Lightweight task switching | Context window grows as skills load |

### Core Django + LangGraph Rules
* **Two Persistence Layers:** Django ORM models (`Conversation`, `AgentRun`) store business records, user ownership, and job statuses; LangGraph `PostgresSaver` stores internal multi-agent state keyed by `thread_id`.
* **Hard Guardrails:** Always enforce `recursion_limit` (e.g., `15`), set `LANGGRAPH_STRICT_MSGPACK=true`, initialize checkpoints via a deployment management command (`setup_agent_checkpoints`), and pass `user_id` / OAuth tokens strictly through runtime `config["configurable"]`—never from LLM tool arguments or checkpoint state.

---

## Part 4: Settled Production Django Architecture (Flask Replaced by Django)

Following our multi-round architectural review for your **React + Vite ChatGPT-style 9-agent hub** (6 specialized modes: `weather`, `email_report`, `google_sheets`, `food_vision`, `image_gen`, `coding` + 3 toggleable capabilities: `rag`, `web_search`, `voice`), every backend, runtime, security, and deployment decision is locked in:

| Area | Settled Production Decision | What Replaced Flask |
| :--- | :--- | :--- |
| **Framework & API** | **Django 5.2 LTS** + **Django Ninja** (Pydantic schemas, async-ready, Swagger `/api/docs`) | Replaces Flask Blueprints + manual JSON dict validation |
| **App Server** | **ASGI**: `gunicorn config.asgi:application -k uvicorn_worker.UvicornWorker` | Replaces WSGI `gunicorn wsgi:app` |
| **Project Layout** | Modular Django apps (`accounts/`, `conversations/`, `uploads/`, `usage/`, `agents_api/`) + pure-Python `ai_engine/` (zero Django imports) bridged by `agents_api/services/runner.py` | Replaces single `app/` package (`routes.py` + `agent.py`) |
| **Multi-Agent Design** | Deterministic `ai_engine/registry.py` routing by `agent_id`, feature-sliced specialist folders (`graph.py`, `prompt.py`, `tools.py`, `schemas.py`), and composable ON/OFF `capabilities/` (`rag`, `web_search`, `voice`) | Scales beyond single `run_agent()` with zero supervisor token overhead |
| **Authentication & OAuth** | **`django-allauth` Headless** + **HttpOnly Session Cookies** + encrypted Google OAuth refresh tokens in `accounts/` (injected via `RunContext`, never stored in LangGraph state), plus demo Service Account fallback for anonymous visitors | Replaces static `X-API-Key` header and manual Flask cookies |
| **Domain & Cookies** | Same parent domain (`app.yourdomain.com` for React + Vite, `api.yourdomain.com` for Django) with `SameSite=Lax` cookies; `X-Session-Token` fallback if testing on free subdomains | Replaces cross-origin Flask CORS-only setup |
| **Rate Limits & Cost Caps** | Django Ninja throttles (`AnonRateThrottle` / `UserRateThrottle`) + PostgreSQL `usage/` token/USD ledger + atomic Redis daily/monthly budget circuit breakers + `recursion_limit` | Replaces `@limiter.limit()` (`flask-limiter`) |
| **Execution & Workers** | Hybrid: fast HTTP turns (`200 OK`) in Django Ninja + **Celery + Redis + Celery Beat** (`config/celery.py`) for heavy jobs (`202 Accepted` for PDF ingestion, email reports, deep research) and scheduled checkpoint pruning / cost rollups | Adds async job execution & scheduling Flask lacked |
| **Storage & DB Pooling** | **PostgreSQL** (Django ORM + LangGraph `PostgresSaver`) with Django 5.2 built-in `psycopg` 3 pooling (`CONN_MAX_AGE=0`, bounded per-worker pool + small LangGraph pool with `prepare_threshold=0`), **Qdrant Cloud** behind `vectorstore.py` (payload-filtered by `user_id` + `document_id`), and **S3/Cloudflare R2** for binaries (URIs only in state) | Replaces stateless setup with full persistence & vector search |
| **Static Assets** | **WhiteNoise** (`CompressedManifestStaticFilesStorage`, `collectstatic` in Docker build) for `/admin/` and `/api/docs`; S3/R2 strictly for user uploads & generated media | Handles Django admin/OpenAPI static files with `DEBUG=False` |
| **Settings & LLM Catalog** | Split `config/settings/{base.py, local.py, prod.py}` validated via `pydantic-settings` + centralized `ai_engine/llm/{factory.py, pricing.py}` | Replaces single `config.py` + `.env` |
| **Observability** | **LangSmith + Sentry + `structlog`** behind an `observability/` wrapper correlated by one `run_id` across logs, crashes, traces, and the `usage/` cost ledger | Upgrades basic Python `logging` + LangSmith env vars |
| **Testing & Evals** | Split top-level `tests/` (free mocked-LLM CI suite) + `evals/` (on-demand live LangSmith evals) | Expands basic `pytest` smoke tests |
| **Hosting & Release Flow** | **Managed PaaS (Railway or Render)** with portable `Dockerfile` + `docker-compose.yml`, dedicated Pre-Deploy Command (`migrate --noinput && setup_agent_checkpoints`), and `/api/health` checking Postgres + Redis | Replaces single-service Flask Render deploy |

---

## Part 5: Interactive Throwaway Prototype (`agents_api/runner_prototype.html`)

To validate the backend request lifecycle before writing production Django code, we built a self-contained, double-clickable HTML logic & state simulator (`agents_api/runner_prototype.html`) featuring a **Free-Play Sandbox**, **4 Guided Walkthroughs**, and a **6-Card Live State Inspector** with clickable `run_id` cross-panel correlation:

1. **Walkthrough 1 (Public Burst & Gated Sandbox):** Verifies anonymous Weather + GPS (`200 OK`), Google Sheets fallback to Demo Service Account sandbox, and `AnonRateThrottle` (`429`) blocking bursts before `ai_engine/` runs (`$0.00` LLM cost).
2. **Walkthrough 2 (Cost Cap & Recursion Guardrail):** Verifies `recursion_limit=15` aborting infinite loops (`500` + partial cost logged + Sentry alert) and the Atomic Redis Budget Circuit Breaker (`$1.00/day`) returning `402` before invoking `ai_engine/`.
3. **Walkthrough 3 (OAuth Secret & Binary Isolation):** Verifies side-by-side that Cloudflare R2 stores raw images (only URIs enter checkpoints) and decrypted Google OAuth access tokens exist only in ephemeral `RunContext`—never in `PostgresSaver` checkpoints (`strict_msgpack: true`) or LangSmith/structlog telemetry (`[REDACTED]`).
4. **Walkthrough 4 (Hybrid Celery, Qdrant RAG & Thread Isolation):** Verifies PDF upload → Celery ingestion into Qdrant Cloud scoped by `{user_id, document_id}`, heavy `email_report` (`202 Accepted` → transient failure → auto-retry → `COMPLETED`), isolated `thread_id` per agent, and Celery Beat checkpoint pruning + daily cost rollup.