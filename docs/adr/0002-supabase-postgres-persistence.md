# Supabase (PostgreSQL) for Persistent Threads and Hub Storage

We chose Supabase (PostgreSQL) as the central persistence engine for conversation `Thread`s, `Turn`s, LangGraph checkpoints, agent memories, and metadata across the 9-agent AI hub. This enables cloud-persisted user threads for portfolio sharing on LinkedIn, eliminates state wipe on server restarts, and provides PostgreSQL-native capabilities like `pgvector` for Agent 07 (RAG).

## Dual-Layer Thread & Checkpoint Architecture
- **Django ORM Relational Tables (UI Read & Query Layer)**:
  - `hub_users` (`id` UUID from Supabase Auth `sub`, `email`, `display_name`, `avatar_url`, `created_at`, `last_seen_at`).
  - `threads` (`thread_id` UUID PK shared verbatim as LangGraph `configurable.thread_id`, `owner_type` `'public' | 'oauth'`, `owner_id`, immutable `agent_id`, `title`, `is_title_custom`, `is_pinned`, `last_model_profile_id`, `created_at`, `updated_at`; indexed on `(owner_type, owner_id, is_pinned DESC, updated_at DESC)`).
  - `turns` (`id` UUID PK, `thread_id` FK `ON DELETE CASCADE`, `role`, `content`, `model_profile_id`, `latency_ms`, `toggles` JSONB, `artifacts` JSONB, `created_at`).
- **LangGraph `PostgresSaver` Checkpoints**: Keyed by the same `thread_id` for stateful agent graph replay/memory. `DELETE /api/threads/:id` runs inside a single Postgres transaction deleting the `Thread` (cascading `turns`) and purging matching `checkpoints`, `checkpoint_blobs`, and `checkpoint_writes` rows for that `thread_id`.
- **Hybrid `Visitor Identity` & Lifecycle**:
  - Public Visitors receive a server-signed `HttpOnly`, `SameSite=Lax`, `Secure` cookie (`hub_visitor_id`) wrapping `vis_<uuid>` (30-day max-age) subject to `Guest Sandbox` quotas (`15 turns / 24h` + `5 active public Threads`, HTTP `429 RATE_LIMITED`) and a **14-day inactivity TTL purge**.
  - Upon Google OAuth sign-in, DRF performs an automatic idempotent merge (`owner_type='oauth'`, `owner_id=user.id`) for all unclaimed guest threads matching the verified `hub_visitor_id` cookie and clears the guest cookie.
  - Each `Thread` remains bound to one `Specialized Agent` while permitting per-`Turn` switching of `Model Profile` and `Capability Toggle`s; sidebar search (`GET /api/threads?q=`) queries Postgres (`threads.title` + `turns.content`) scoped strictly to the caller.

## Considered Options
- **Raw LangGraph Checkpoints Only (No Relational `threads`/`turns` Tables)**: Rejected because deserializing binary checkpoint blobs is unsuitable for paginated sidebar search, pinning, per-turn `Model Profile` badges, and structured `Artifact` rendering.
- **Local SQLite**: Zero setup for local development, but threads and uploads are wiped or locked when deploying to cloud hosting for public portfolio demos.
- **In-Memory Store**: Rejected because conversations and context would be lost on page refresh or server restart.
