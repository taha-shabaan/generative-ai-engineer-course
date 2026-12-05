import os
from typing import Any

from agents.vector_store import get_vector_store
from ai_engine.capabilities import (
    run_pre_llm_enrichment as _engine_run_pre_llm_enrichment,
    search_web_context,
)


def retrieve_rag_context(
    query: str,
    attachment_ids: list[str] | None = None,
    max_chunks: int = 3,
) -> list[dict[str, str]]:
    """
    Retrieve pre-LLM RAG chunks via the configured ENV_VECTOR_STORE_PROVIDER
    (pgvector | pinecone | chroma per ADR 0003).
    """
    provider = (
        os.environ.get('ENV_VECTOR_STORE_PROVIDER')
        or os.environ.get('VECTOR_STORE_PROVIDER', 'pgvector')
    ).strip().lower()
    return get_vector_store(provider=provider).retrieve(
        query,
        attachment_ids=attachment_ids,
        max_chunks=max_chunks,
    )


def run_pre_llm_enrichment(
    message: str,
    toggles: dict[str, Any],
    attachment_ids: list[str] | None = None,
) -> dict[str, Any]:
    """
    Execute Web Search, RAG, and Voice Capability Toggles pre-LLM so they work
    across all Model Profiles regardless of native tool-calling support.
    """
    return _engine_run_pre_llm_enrichment(
        message=message,
        toggles=toggles,
        attachment_ids=attachment_ids,
        web_searcher=search_web_context,
        rag_retriever=retrieve_rag_context,
    )
