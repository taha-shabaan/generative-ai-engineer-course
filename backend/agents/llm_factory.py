"""Django-layer bridge to pure-Python ai_engine LLM & AgentRegistry."""

from collections.abc import Iterator
import uuid
from typing import Any

from agents import capabilities, multimodal
from ai_engine.context import RunContext
from ai_engine.llm import create_chat_model, extract_chunk_text
from ai_engine.prompts import AGENT_SYSTEM_PROMPTS
from ai_engine.registry import AgentRegistry

_AGENT_SYSTEM_PROMPTS = AGENT_SYSTEM_PROMPTS
_extract_chunk_text = extract_chunk_text

_default_registry = AgentRegistry()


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
    Yields event dicts: {'type': 'token.delta', 'delta': str} or {'type': 'artifact.ready', 'artifact': dict}.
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

    return _default_registry.stream_turn(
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
    )
