"""Pure-Python pre-LLM Capability Toggle enrichment."""

from collections.abc import Callable, Mapping, Sequence
import os
from typing import Any

import httpx

WebSearcher = Callable[[str], list[dict[str, str]]]
RagRetriever = Callable[[str, list[str] | None], list[dict[str, str]]]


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


def run_pre_llm_enrichment(
    *,
    message: str,
    toggles: Mapping[str, Any],
    attachment_ids: Sequence[str] | None = None,
    web_searcher: WebSearcher = search_web_context,
    rag_retriever: RagRetriever | None = None,
) -> dict[str, Any]:
    """Execute Web Search, RAG, and Voice Capability Toggles pre-LLM."""
    context_blocks: list[str] = []
    artifacts: list[dict[str, Any]] = []
    att_list = list(attachment_ids) if attachment_ids else None

    if toggles.get('web_search'):
        web_results = web_searcher(message)
        if web_results:
            formatted = '\n'.join(
                f"- {r.get('title', 'Result')}: {r.get('snippet', '')}"
                for r in web_results
            )
            context_blocks.append(f'Pre-LLM Web Search Context:\n{formatted}')
        else:
            context_blocks.append('Web Search context is enabled.')

    if toggles.get('rag'):
        rag_chunks = rag_retriever(message, att_list) if rag_retriever is not None else []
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
