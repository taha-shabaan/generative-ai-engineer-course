from __future__ import annotations

import os
from collections.abc import Iterator
from typing import TYPE_CHECKING, Any

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage

from agents import multimodal
from agents.capabilities import run_pre_llm_enrichment

if TYPE_CHECKING:
    from agents.models import HubUser

_PROVIDER_BASE_URLS: dict[str, str] = {
    'Groq': 'https://api.groq.com/openai/v1',
    'xAI': 'https://api.xai.com/v1',
}

_AGENT_SYSTEM_PROMPTS: dict[str, str] = {
    'general': 'You are the 9-Agent AI Hub General Assistant. Be concise, accurate, and helpful.',
    'weather': 'You are the Weather AI agent. Provide clear forecast and climate guidance.',
    'email': 'You are the Email Report agent. Draft structured, executive-ready email KPI reports.',
    'sheets': 'You are the Google Sheets agent. Analyze tabular data and summarize changes clearly.',
    'food': 'You are the Food Photo Vision agent. Estimate dish nutrition, calories, and macros.',
    'image': 'You are the Image Gen agent. Describe and confirm studio visual generation prompts.',
    'coding': 'You are the Coding & Artifacts agent. Produce clean, production-ready code.',
}


def create_chat_model(model_profile: dict[str, Any]) -> BaseChatModel:
    """Instantiate a LangChain BaseChatModel for the selected Cloud or Local Model Profile."""
    model_id = str(model_profile['id'])
    provider = str(model_profile.get('provider', ''))
    tier = str(model_profile.get('tier', 'cloud'))

    if provider == 'Google':
        from langchain_google_genai import ChatGoogleGenerativeAI

        api_key = os.environ.get('GEMINI_API_KEY') or os.environ.get('GOOGLE_API_KEY', '')
        return ChatGoogleGenerativeAI(model=model_id, google_api_key=api_key, streaming=True)

    from langchain_openai import ChatOpenAI

    if tier == 'local':
        base_url = os.environ.get('ENV_LOCAL_LLM_BASE_URL', 'http://localhost:11434').rstrip('/')
        if not base_url.endswith('/v1'):
            base_url = f'{base_url}/v1'
        local_model_name = model_id.removeprefix('ollama/')
        return ChatOpenAI(
            model=local_model_name,
            base_url=base_url,
            api_key='local-runtime',
            streaming=True,
        )

    if provider == 'Groq':
        api_key = os.environ.get('GROQ_API_KEY', '')
        groq_model = model_id.removeprefix('groq/')
        return ChatOpenAI(
            model=groq_model,
            base_url=_PROVIDER_BASE_URLS['Groq'],
            api_key=api_key,
            streaming=True,
        )

    if provider == 'xAI':
        api_key = os.environ.get('XAI_API_KEY') or os.environ.get('GROK_API_KEY', '')
        return ChatOpenAI(
            model=model_id,
            base_url=_PROVIDER_BASE_URLS['xAI'],
            api_key=api_key,
            streaming=True,
        )

    api_key = os.environ.get('OPENAI_API_KEY', '')
    openai_model = model_id.removeprefix('openai-')
    return ChatOpenAI(model=openai_model, api_key=api_key, streaming=True)


def _extract_chunk_text(chunk: Any) -> str:
    content = getattr(chunk, 'content', '')
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            if isinstance(item, dict) and isinstance(item.get('text'), str):
                parts.append(item['text'])
            elif isinstance(item, str):
                parts.append(item)
        return ''.join(parts)
    return ''


def stream_chat_completion(
    model_profile: dict[str, Any],
    agent_id: str,
    message: str,
    history: list[dict[str, str]],
    toggles: dict[str, Any],
    location: dict[str, Any] | None = None,
    attachment_ids: list[str] | None = None,
    owner: HubUser | None = None,
) -> Iterator[dict[str, Any]]:
    """
    Stream token deltas and optional artifacts for a turn using the Pluggable LLM Factory.
    Yields event dicts: {'type': 'token.delta', 'delta': str} or {'type': 'artifact.ready', 'artifact': dict}.
    """
    enrichment = run_pre_llm_enrichment(
        message=message,
        toggles=toggles,
        attachment_ids=attachment_ids,
        owner=owner,
    )
    for artifact in enrichment['artifacts']:
        yield {'type': 'artifact.ready', 'artifact': artifact}

    if agent_id == 'image':
        image_result = multimodal.generate_image_for_prompt(
            prompt=message,
            provider=multimodal.get_configured_image_provider(),
        )
        artifact = image_result.get('artifact')
        if isinstance(artifact, dict):
            yield {'type': 'artifact.ready', 'artifact': artifact}
        summary = str(image_result.get('summary', '')).strip()
        if summary:
            yield {'type': 'token.delta', 'delta': summary}
        return

    llm = create_chat_model(model_profile)
    system_prompt = _AGENT_SYSTEM_PROMPTS.get(agent_id, _AGENT_SYSTEM_PROMPTS['general'])
    for block in enrichment['context_blocks']:
        system_prompt += f'\n\n{block}'
    if location and 'latitude' in location and 'longitude' in location:
        system_prompt += f" User coordinates: ({location['latitude']}, {location['longitude']})."

    messages: list[Any] = [SystemMessage(content=system_prompt)]
    for item in history:
        if item.get('role') == 'user':
            messages.append(HumanMessage(content=item.get('content', '')))
        elif item.get('role') == 'assistant':
            messages.append(AIMessage(content=item.get('content', '')))

    image_blocks: list[dict[str, Any]] = []
    for att_id in attachment_ids or []:
        attachment = multimodal.get_uploaded_attachment(att_id)
        if attachment and str(attachment.get('mime_type', '')).startswith('image/') and attachment.get('url'):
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

    for chunk in llm.stream(messages):
        delta = _extract_chunk_text(chunk)
        if delta:
            yield {'type': 'token.delta', 'delta': delta}
