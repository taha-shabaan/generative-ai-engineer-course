import os
from typing import Any

import httpx

from agents.models import HubUser
from agents.vector_store import get_vector_store


def search_web_context(query: str, max_results: int = 3) -> list[dict[str, str]]:
    """Run pre-LLM web search using Tavily when configured, or return empty list."""
    api_key = os.environ.get('TAVILY_API_KEY', '').strip()
    if not api_key or not query.strip():
        return []

    try:
        response = httpx.post(
            'https://api.tavily.com/search',
            json={'api_key': api_key, 'query': query, 'max_results': max_results},
            timeout=5.0,
        )
        response.raise_for_status()
        results = response.json().get('results', [])
        return [
            {
                'title': str(item.get('title', 'Web Result')),
                'snippet': str(item.get('content', '')),
                'url': str(item.get('url', '')),
            }
            for item in results[:max_results]
            if isinstance(item, dict)
        ]
    except Exception:
        return []


def retrieve_rag_context(
    query: str,
    attachment_ids: list[str] | None = None,
    owner: HubUser | None = None,
    max_chunks: int = 3,
) -> list[dict[str, str]]:
    """
    Retrieve pre-LLM RAG chunks via the configured ENV_VECTOR_STORE_PROVIDER
    (pgvector | pinecone | chroma per ADR 0003), scoped to the active owner.
    """
    provider = (
        os.environ.get('ENV_VECTOR_STORE_PROVIDER')
        or os.environ.get('VECTOR_STORE_PROVIDER', 'pgvector')
    ).strip().lower()
    return get_vector_store(provider=provider).retrieve(
        query,
        attachment_ids=attachment_ids,
        owner=owner,
        max_chunks=max_chunks,
    )


def run_pre_llm_enrichment(
    message: str,
    toggles: dict[str, Any],
    attachment_ids: list[str] | None = None,
    owner: HubUser | None = None,
) -> dict[str, Any]:
    """
    Execute Web Search, RAG, and Voice Capability Toggles pre-LLM so they work
    across all Model Profiles regardless of native tool-calling support.
    """
    context_blocks: list[str] = []
    artifacts: list[dict[str, Any]] = []

    if toggles.get('web_search'):
        web_results = search_web_context(message)
        if web_results:
            formatted = '\n'.join(
                f"- {r.get('title', 'Result')}: {r.get('snippet', '')}"
                for r in web_results
            )
            context_blocks.append(f'Pre-LLM Web Search Context:\n{formatted}')
        else:
            context_blocks.append('Web Search context is enabled.')

    if toggles.get('rag'):
        rag_chunks = retrieve_rag_context(
            message,
            attachment_ids=attachment_ids,
            owner=owner,
        )
        if rag_chunks:
            formatted = '\n'.join(
                f"- [{c.get('source', 'doc')}] {c.get('content', '')}"
                for c in rag_chunks
            )
            context_blocks.append(f'Pre-LLM RAG Document Context:\n{formatted}')
            artifacts.append(
                {
                    'id': f'rag_{len(rag_chunks)}',
                    'kind': 'rag_doc',
                    'title': rag_chunks[0].get('source', 'RAG Context'),
                    'content': formatted,
                }
            )
        else:
            context_blocks.append('RAG document context is enabled.')

    voice_enabled = bool(toggles.get('voice_auto_speak') or toggles.get('voice'))
    if voice_enabled:
        context_blocks.append(
            'Voice Auto-Speak is enabled: keep the response clear, concise, and natural for spoken playback.'
        )

    return {
        'context_blocks': context_blocks,
        'artifacts': artifacts,
        'voice_ready': voice_enabled,
    }
