"""Deterministic 7-Agent LangGraph routing registry with ephemeral Run Context isolation."""

from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass
import threading
from typing import Any, TypedDict

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langgraph.config import get_config, get_stream_writer
from langgraph.graph import END, START, StateGraph

from ai_engine.capabilities import RagRetriever, WebSearcher, run_pre_llm_enrichment, search_web_context
from ai_engine.checkpoint import STRICT_RECURSION_LIMIT
from ai_engine.context import RunContext
from ai_engine.llm import (
    calculate_image_cost_usd,
    calculate_token_cost_usd,
    create_chat_model,
    estimate_messages_tokens,
    estimate_tokens_from_text,
    extract_chunk_text,
    extract_chunk_usage,
)
from ai_engine.prompts import AGENT_IDS, build_system_prompt
from ai_engine.workspace import WorkspaceHttpRequester, build_workspace_enrichment

ModelFactory = Callable[[Mapping[str, Any]], Any]
ImageGenerator = Callable[[str, str | None], dict[str, Any]]
AttachmentGetter = Callable[[str], dict[str, Any] | None]


class SpecialistState(TypedDict):
    """Checkpoint-safe LangGraph state. Never holds RunContext, tokens, or raw GPS."""

    agent_id: str
    user_message: str
    response_text: str
    artifacts: list[dict[str, Any]]


@dataclass(frozen=True, slots=True)
class _EphemeralExecution:
    run_context: RunContext
    history: Sequence[Mapping[str, str]]
    model_factory: ModelFactory
    web_searcher: WebSearcher
    rag_retriever: RagRetriever | None
    image_generator: ImageGenerator | None
    attachment_getter: AttachmentGetter | None
    workspace_http_requester: WorkspaceHttpRequester | None = None


def _build_langchain_messages(
    *,
    system_prompt: str,
    history: Sequence[Mapping[str, str]],
    message: str,
    attachment_ids: Sequence[str],
    attachment_getter: AttachmentGetter | None,
) -> list[Any]:
    messages: list[Any] = [SystemMessage(content=system_prompt)]
    for item in history:
        role = item.get('role')
        content = item.get('content', '')
        if role == 'user':
            messages.append(HumanMessage(content=content))
        elif role == 'assistant':
            messages.append(AIMessage(content=content))

    image_blocks: list[dict[str, Any]] = []
    if attachment_getter is not None:
        for att_id in attachment_ids:
            attachment = attachment_getter(att_id)
            if (
                attachment
                and str(attachment.get('mime_type', '')).startswith('image/')
                and attachment.get('url')
            ):
                image_blocks.append({'type': 'image_url', 'image_url': {'url': attachment['url']}})

    if image_blocks:
        messages.append(
            HumanMessage(
                content=[
                    {'type': 'text', 'text': message},
                    *image_blocks,
                ]
            )
        )
    else:
        messages.append(HumanMessage(content=message))
    return messages


class AgentRegistry:
    """Deterministic dispatcher across all 7 Specialized Agent LangGraph workflows."""

    def __init__(self, *, checkpointer: Any | None = None) -> None:
        self._checkpointer = checkpointer
        self._lock = threading.Lock()
        self._ephemeral_runs: dict[str, _EphemeralExecution] = {}
        self._graphs: dict[str, Any] = {
            agent_id: self._compile_specialist_graph(agent_id)
            for agent_id in AGENT_IDS
        }

    def _compile_specialist_graph(self, agent_id: str) -> Any:
        def execute_specialist(state: SpecialistState) -> dict[str, Any]:
            cfg = get_config()
            run_id = str((cfg.get('metadata') or {}).get('run_id', ''))
            with self._lock:
                bundle = self._ephemeral_runs.get(run_id)
            if bundle is None:
                raise RuntimeError(f'Missing ephemeral RunContext for run_id={run_id}')

            ctx = bundle.run_context
            writer = get_stream_writer()

            enrichment = run_pre_llm_enrichment(
                message=state['user_message'],
                toggles=ctx.toggles,
                attachment_ids=ctx.attachment_ids,
                web_searcher=bundle.web_searcher,
                rag_retriever=bundle.rag_retriever,
            )
            workspace_enrichment = build_workspace_enrichment(
                agent_id=agent_id,
                access_token=ctx.workspace_access_token,
                is_guest_sandbox=ctx.is_guest_sandbox,
                http_requester=bundle.workspace_http_requester,
            )
            context_blocks = [*enrichment['context_blocks'], *workspace_enrichment['context_blocks']]
            collected_artifacts: list[dict[str, Any]] = []
            for artifact in [*enrichment['artifacts'], *workspace_enrichment['artifacts']]:
                collected_artifacts.append(artifact)
                writer({'type': 'artifact.ready', 'artifact': artifact})

            if agent_id == 'image':
                if bundle.image_generator is None:
                    raise RuntimeError('Image generator callback is required for the image agent.')
                image_result = bundle.image_generator(state['user_message'], None)
                artifact = image_result.get('artifact')
                if isinstance(artifact, dict):
                    collected_artifacts.append(artifact)
                    writer({'type': 'artifact.ready', 'artifact': artifact})
                summary = str(image_result.get('summary', '')).strip()
                if summary:
                    writer({'type': 'token.delta', 'delta': summary})
                image_cost = calculate_image_cost_usd(image_result)
                writer({
                    'type': 'usage',
                    'input_tokens': estimate_tokens_from_text(state['user_message']),
                    'output_tokens': estimate_tokens_from_text(summary),
                    'cost_usd': f'{image_cost:.6f}',
                })
                return {'response_text': summary, 'artifacts': collected_artifacts}

            llm = bundle.model_factory(ctx.model_profile)
            system_prompt = build_system_prompt(
                agent_id,
                context_blocks=context_blocks,
                raw_location=ctx.raw_location,
            )
            messages = _build_langchain_messages(
                system_prompt=system_prompt,
                history=bundle.history,
                message=state['user_message'],
                attachment_ids=ctx.attachment_ids,
                attachment_getter=bundle.attachment_getter,
            )

            chunks: list[str] = []
            meta_input_tokens = 0
            meta_output_tokens = 0
            for chunk in llm.stream(messages):
                delta = extract_chunk_text(chunk)
                if delta:
                    chunks.append(delta)
                    writer({'type': 'token.delta', 'delta': delta})
                in_tok, out_tok = extract_chunk_usage(chunk)
                if in_tok > meta_input_tokens:
                    meta_input_tokens = in_tok
                if out_tok > meta_output_tokens:
                    meta_output_tokens = out_tok

            full_text = ''.join(chunks)
            input_tokens = meta_input_tokens if meta_input_tokens > 0 else estimate_messages_tokens(messages)
            output_tokens = meta_output_tokens if meta_output_tokens > 0 else estimate_tokens_from_text(full_text)
            cost_usd = calculate_token_cost_usd(
                ctx.model_profile,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
            )
            writer({
                'type': 'usage',
                'input_tokens': input_tokens,
                'output_tokens': output_tokens,
                'cost_usd': f'{cost_usd:.6f}',
            })

            return {
                'response_text': full_text,
                'artifacts': collected_artifacts,
            }

        builder = StateGraph(SpecialistState)
        builder.add_node('specialist', execute_specialist)
        builder.add_edge(START, 'specialist')
        builder.add_edge('specialist', END)
        return builder.compile(checkpointer=self._checkpointer)

    def stream_turn(
        self,
        *,
        run_context: RunContext,
        message: str,
        history: Sequence[Mapping[str, str]],
        model_factory: ModelFactory = create_chat_model,
        web_searcher: WebSearcher = search_web_context,
        rag_retriever: RagRetriever | None = None,
        image_generator: ImageGenerator | None = None,
        attachment_getter: AttachmentGetter | None = None,
        workspace_http_requester: WorkspaceHttpRequester | None = None,
        recursion_limit: int = STRICT_RECURSION_LIMIT,
    ) -> Iterator[dict[str, Any]]:
        """Deterministically route to the requested Specialized Agent and stream events."""
        graph = self._graphs.get(run_context.agent_id)
        if graph is None:
            raise ValueError(f'Unsupported agent_id: {run_context.agent_id}')

        bundle = _EphemeralExecution(
            run_context=run_context,
            history=history,
            model_factory=model_factory,
            web_searcher=web_searcher,
            rag_retriever=rag_retriever,
            image_generator=image_generator,
            attachment_getter=attachment_getter,
            workspace_http_requester=workspace_http_requester,
        )
        with self._lock:
            self._ephemeral_runs[run_context.run_id] = bundle

        config = run_context.to_checkpoint_config(recursion_limit=recursion_limit)
        initial_state: SpecialistState = {
            'agent_id': run_context.agent_id,
            'user_message': message,
            'response_text': '',
            'artifacts': [],
        }

        try:
            for event in graph.stream(initial_state, config=config, stream_mode='custom'):
                if isinstance(event, dict):
                    yield event
        finally:
            with self._lock:
                self._ephemeral_runs.pop(run_context.run_id, None)
