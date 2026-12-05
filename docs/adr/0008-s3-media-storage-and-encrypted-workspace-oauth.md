# S3 Media Storage (Key/URI-Only State) and Encrypted Google Workspace OAuth Separation

We store all uploaded binary `Attachment`s (photos, audio recordings, PDFs) and generated images in **Amazon S3**—persisting only canonical S3 object keys/URIs in `Turn.artifacts` and LangGraph `PostgresSaver` checkpoints, and minting short-lived presigned HTTPS URLs on API read. Separately from Supabase Auth identity verification (ADR-0002), Django stores **encrypted Google Workspace OAuth refresh tokens** for signed-in users so short-lived decrypted access tokens enter `ai_engine/` strictly via ephemeral `Run Context`, while anonymous visitors fall back to the `Guest Sandbox` (`WorkspaceSheet` / simulated email).

## Considered Options
- **S3 Canonical Keys/URIs + On-Read Presigned URLs (Chosen)**: Keeps binary blobs out of Postgres and LangGraph checkpoints while preventing expired presigned URLs from breaking historical threads.
- **Store Raw Presigned URLs or Binary Blobs Directly**: Rejected because presigned URLs expire in `Turn` history and raw binaries bloat `PostgresSaver` MsgPack checkpoints.
- **Supabase Storage / Cloudflare R2**: Rejected as the initial default for media binaries in favor of S3 per product requirement, though a thin storage adapter preserves swap flexibility; `pgvector` (ADR-0003) remains the default RAG vector store.

## Consequences
- Signed-in `Email Report` and `Google Sheets` tools act on real user Google Workspace data when authorized, whereas unauthenticated guests remain safely sandboxed.
- S3 lifecycle/deletion must stay coordinated with `Thread` deletion so orphaned media objects do not accumulate.
