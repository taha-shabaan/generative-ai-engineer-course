# Pluggable Vector Store Adapter (Pinecone, Supabase pgvector, Chroma)

We adopted a Vector Store Factory pattern for Agent 07 (RAG) that allows switching between Pinecone, Supabase pgvector, and local Chroma via configuration (`VECTOR_STORE_PROVIDER`). This provides Pinecone as a managed vector index while maintaining zero-lock-in flexibility to switch to Supabase pgvector or local Chroma for offline development.

## Considered Options
- **Hardcoded Supabase pgvector**: Simple single-database setup, but restricts testing or deployments where an external managed vector index like Pinecone is preferred.
- **Hardcoded Pinecone**: Production-grade managed vector store, but requires active Pinecone API credentials even for quick local runs.
- **Pluggable Factory (Chosen)**: Encapsulates indexing and retrieval behind LangChain's unified `VectorStore` interface, configurable via environment variable.
