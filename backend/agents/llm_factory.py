"""Django-layer bridge to pure-Python ai_engine LLM & AgentRegistry."""

from collections.abc import Iterator
import os
import threading
import uuid
from typing import Any
from urllib.parse import quote_plus

from django.conf import settings
import structlog

from agents import capabilities, multimodal
from ai_engine.checkpoint import STRICT_RECURSION_LIMIT, build_checkpointer_from_url
from ai_engine.context import RunContext
from ai_engine.llm import create_chat_model, extract_chunk_text
from ai_engine.prompts import AGENT_SYSTEM_PROMPTS
from ai_engine.registry import AgentRegistry

_AGENT_SYSTEM_PROMPTS = AGENT_SYSTEM_PROMPTS
_extract_chunk_text = extract_chunk_text
_logger = structlog.get_logger('agents.llm_factory')

_registry_lock = threading.Lock()
_default_registry: AgentRegistry | None = None


def _resolve_checkpoint_db_url() -> str:
    """Build a PostgreSQL connection string from Django DATABASES['default'] or env."""
    db_cfg = (getattr(settings, 'DATABASES', {}) or {}).get('default') or {}
    if db_cfg.get('ENGINE') == 'django.db.backends.postgresql' and db_cfg.get('NAME'):
        user = quote_plus(str(db_cfg.get('USER') or ''))
        password = quote_plus(str(db_cfg.get('PASSWORD') or ''))
        host = str(db_cfg.get('HOST') or 'localhost')
        port = str(db_cfg.get('PORT') or 5432)
        name = str(db_cfg.get('NAME') or 'postgres')
        auth = f'{user}:{password}@' if user or password else ''
        sslmode = str((db_cfg.get('OPTIONS') or {}).get('sslmode') or '').strip()
        query = f'?sslmode={quote_plus(sslmode)}' if sslmode else ''
        return f'postgresql://{auth}{host}:{port}/{name}{query}'
    return (
        os.environ.get('ENV_DATABASE_URL')
        or os.environ.get('DATABASE_URL')
        or os.environ.get('SUPABASE_DB_URL')
        or ''
    ).strip()


def get_runtime_registry(*, force_refresh: bool = False) -> AgentRegistry:
    """Lazily initialize the runtime AgentRegistry wired with PostgresSaver when available."""
    global _default_registry
    with _registry_lock:
        if _default_registry is not None and not force_refresh:
            return _default_registry

        checkpointer: Any | None = None
        db_url = _resolve_checkpoint_db_url()
        if db_url:
            try:
                checkpointer = build_checkpointer_from_url(db_url)
            except Exception as exc:
                _logger.warning(
                    'checkpointer.unavailable',
                    str_error_message=str(exc) or 'PostgresSaver initialization failed',
                )
        _default_registry = AgentRegistry(checkpointer=checkpointer)
        return _default_registry


def reset_runtime_registry() -> None:
    """Clear the cached runtime AgentRegistry (primarily for tests)."""
    global _default_registry
    with _registry_lock:
        _default_registry = None


def stream_chat_completion(
    model_profile: dict[str, Any],
    agent_id: str,
    message: str,
    history: list[dict[str, str]],
    toggles: dict[str, Any],
    location: dict[str, Any] | None = None,
    attachment_ids: list[str] | None = None,
    *,
    run_context: RunContext | None = None,
) -> Iterator[dict[str, Any]]:
    """
    Bridge Django TurnRunner into the pure-Python ai_engine AgentRegistry.
    Yields event dicts:
      - {'type': 'token.delta', 'delta': str}
      - {'type': 'artifact.ready', 'artifact': dict}
      - {'type': 'usage', 'input_tokens': int, 'output_tokens': int, 'cost_usd': str}
    """
    ctx = run_context or RunContext(
        run_id=str(uuid.uuid4()),
        id_correlation='',
        thread_id='',
        agent_id=agent_id,
        model_profile=model_profile,
        visitor_id='',
        is_authenticated=False,
        is_guest_sandbox=True,
        toggles=toggles,
        attachment_ids=tuple(attachment_ids or ()),
        raw_location=location,
    )

    prefetched_attachments: dict[str, dict[str, Any]] = {}
    for att_id in ctx.attachment_ids:
        att = multimodal.get_uploaded_attachment(att_id)
        if att is not None:
            prefetched_attachments[att_id] = att

    return get_runtime_registry().stream_turn(
        run_context=ctx,
        message=message,
        history=history,
        model_factory=create_chat_model,
        web_searcher=capabilities.search_web_context,
        rag_retriever=capabilities.retrieve_rag_context,
        image_generator=lambda prompt, provider=None: multimodal.generate_image_for_prompt(
            prompt=prompt,
            provider=provider or multimodal.get_configured_image_provider(),
            thread_id=ctx.thread_id or None,
        ),
        attachment_getter=lambda att_id: (
            prefetched_attachments.get(att_id)
            or multimodal.get_uploaded_attachment(att_id)
        ),
        recursion_limit=STRICT_RECURSION_LIMIT,
    )
