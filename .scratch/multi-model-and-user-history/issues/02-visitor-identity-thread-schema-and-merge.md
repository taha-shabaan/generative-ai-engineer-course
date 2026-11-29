# Hybrid Visitor Identity, Postgres Thread/Turn Schema & Guest-to-OAuth Merge

Type: grilling
Status: resolved

## Question

How should Supabase PostgreSQL model `users`, `threads`, and `turns` alongside LangGraph `PostgresSaver`, and what are the exact lifecycle rules for per-user conversation history?

Specifically settle:
1. Relational schema (`threads`: `thread_id`, `owner_type`, `owner_id`, `agent_id`, `title`, `is_pinned`, `created_at`, `updated_at`; `turns`: `id`, `thread_id`, `role`, `content`, `model_profile_id`, `toggles`, `artifacts`, `created_at`), REST endpoints (`/api/threads`, `PATCH /api/threads/:id`, `DELETE /api/threads/:id`), and cascade deletion with LangGraph checkpoints.
2. Guest `visitor_id` signed cookie policy, retention/cleanup TTL, and exact merge-on-login flow when a Public Visitor signs in with Google OAuth (automatic claim vs. confirmation prompt, rate-limit handling).
3. Thread title generation, sidebar search, and whether a `Thread` is permanently pinned to one Specialized Agent or can switch agents mid-thread.

## Answer

Locked via `grilling` Rounds 1 (`Q1`–`Q4`, confirmed by user) and synced with [0002-supabase-postgres-persistence.md](file:///home/taha/contents/AI/aiEngineering/codes/docs/adr/0002-supabase-postgres-persistence.md) and [GLOSSARY.md](file:///home/taha/contents/AI/aiEngineering/codes/GLOSSARY.md):

1. **Dual-Layer Supabase Postgres Schema, REST Endpoints & `PostgresSaver` Cascade (`Q1`)**:
   - **Django ORM Relational Tables** (UI read/query/metadata source of truth):
     - `hub_users`: `id` (UUID PK synced from Supabase Auth JWT `sub`), `email`, `display_name`, `avatar_url`, `created_at`, `last_seen_at`.
     - `threads`: `thread_id` (UUID PK — **shared verbatim as LangGraph `configurable.thread_id`**), `owner_type` (`'public' | 'oauth'`), `owner_id` (signed `visitor_id` string or `hub_users.id`), `agent_id`, `title`, `is_title_custom` (`boolean`, default `false`), `is_pinned` (`boolean`, default `false`), `last_model_profile_id`, `created_at`, `updated_at`. Indexed on `(owner_type, owner_id, is_pinned DESC, updated_at DESC)`.
     - `turns`: `id` (UUID PK), `thread_id` (FK -> `threads.thread_id`, `ON DELETE CASCADE`), `role` (`'user' | 'assistant'`), `content` (`text`), `model_profile_id` (`nullable` on user turn or stamped with requested profile), `latency_ms`, `toggles` (`jsonb`), `artifacts` (`jsonb`), `created_at`.
   - **REST Endpoints**:
     - `GET /api/threads` — caller-scoped sidebar list (supports `?q=` search and `?agent_id=` filter; ordered `is_pinned DESC, updated_at DESC`).
     - `GET /api/threads/:id` — returns `Thread` metadata and chronologically ordered `Turn`s without deserializing raw LangGraph blobs.
     - `PATCH /api/threads/:id` — updates `title` (automatically sets `is_title_custom = true`) and/or `is_pinned`.
     - `DELETE /api/threads/:id` — runs inside an atomic Postgres transaction deleting the `Thread` row (cascading `turns`) and purging matching LangGraph `checkpoints`, `checkpoint_blobs`, and `checkpoint_writes` rows for that `thread_id`.

2. **Guest `Visitor Identity` Cookie, `Guest Sandbox` Limits & Cleanup TTL (`Q2`)**:
   - **Signed Cookie (`hub_visitor_id`)**: Minted server-side on the first `/api/me` or `/api/chat` request without an OAuth JWT using Django cryptographic signing (`TimestampSigner`), stored in an `HttpOnly`, `SameSite=Lax`, `Secure` (HTTPS) cookie (`30-day` max-age) wrapping `vis_<uuid>`. Browser JavaScript never reads, constructs, or supplies `visitor_id` in payloads.
   - **`Guest Sandbox` Limits**: Public Visitors are capped at **15 turns per 24 hours** (enforced per verified `visitor_id` + IP burst guard) and **5 active public `Thread`s**. Exceeding either limit returns HTTP `429 RATE_LIMITED` with `{ id_correlation, error_code, message }` prompting Google OAuth sign-in. Signed-in OAuth users bypass Guest Sandbox caps.
   - **Retention TTL**: Unclaimed `owner_type='public'` `Thread`s inactive for **14 days** (`updated_at < now() - interval '14 days'`) are purged—along with their `turns` and LangGraph checkpoints—by a scheduled Django management command.

3. **Guest-to-OAuth Merge Flow (`Q3`)**:
   - **Automatic Idempotent Claim**: On the first authenticated request (`POST /api/auth/merge-guest` or `/api/me` session sync after Google OAuth sign-in via Supabase Auth JWT) while a valid signed `hub_visitor_id` cookie is present, DRF atomically updates `owner_type = 'oauth'`, `owner_id = user.id` on all unclaimed `owner_type = 'public'` `Thread`s for that `visitor_id` (preserving `thread_id` and LangGraph `PostgresSaver` checkpoints intact alongside any pre-existing OAuth threads), clears the `hub_visitor_id` cookie, and returns `{ merged_count }` so the frontend triggers a non-blocking toast (`"Saved N guest threads to your account"`).

4. **Auto Thread Naming, Sidebar Search & `Specialized Agent` Binding (`Q4`)**:
   - **Title Generation**: Turn 1 writes an immediate trimmed preview (`first 48 chars` of user prompt) for instant sidebar display, then updates `threads.title` to a concise 4–6 word summary at the end of Turn 1 (`turn.completed`) unless `is_title_custom = true` (user manual `PATCH` renames are never overwritten).
   - **Sidebar Search**: `GET /api/threads?q=` runs server-side Postgres case-insensitive search (`threads.title ILIKE` + `turns.content ILIKE`) strictly scoped to the verified caller `(owner_type, owner_id)`.
   - **`Specialized Agent` Pinning**: Each `Thread` is permanently pinned to one `Specialized Agent` (`threads.agent_id` immutable after creation) so LangGraph `PostgresSaver` graph state schemas never collide mid-thread. Within a `Thread`, users can switch `Model Profile` (Cloud or Local) and `Capability Toggle`s (`Web Search`, `RAG`, `Voice`) freely per `Turn`.
