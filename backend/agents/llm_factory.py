import os
import re
from collections.abc import Iterator
from typing import Any

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage

from agents import multimodal
from agents.capabilities import run_pre_llm_enrichment

AGENT_CAPABILITY_REQUIREMENTS: dict[str, dict[str, bool]] = {
    'general': {'tools': False, 'vision': False},
    'weather': {'tools': True, 'vision': False},
    'email': {'tools': True, 'vision': False},
    'sheets': {'tools': True, 'vision': False},
    'food': {'tools': False, 'vision': True},
    'image': {'tools': False, 'vision': False},
    'coding': {'tools': True, 'vision': False},
}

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


def get_agent_requirements(agent_id: str) -> dict[str, bool]:
    """Return the capability requirements for a Specialized Agent."""
    return AGENT_CAPABILITY_REQUIREMENTS.get(agent_id, {'tools': False, 'vision': False})


def find_suggested_fallback(
    catalog: dict[str, Any],
    requires_tools: bool = False,
    requires_vision: bool = False,
) -> str | None:
    """Find the closest available Model Profile matching required capabilities."""
    candidates = list(catalog.get('cloud', []))
    if catalog.get('local_runtime', {}).get('status') == 'online':
        candidates.extend(catalog.get('local', []))

    for profile in candidates:
        if not profile.get('available', False):
            continue
        caps = profile.get('capabilities', {})
        if requires_tools and not caps.get('tools', False):
            continue
        if requires_vision and not caps.get('vision', False):
            continue
        return str(profile['id'])
    return None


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
) -> Iterator[dict[str, Any]]:
    """
    Stream token deltas and optional artifacts for a turn using the Pluggable LLM Factory.
    Yields event dicts: {'type': 'token.delta', 'delta': str} or {'type': 'artifact.ready', 'artifact': dict}.
    """
    enrichment = run_pre_llm_enrichment(
        message=message,
        toggles=toggles,
        attachment_ids=attachment_ids,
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


def refine_thread_title(first_message: str, assistant_reply: str = '') -> str:
    """Refine a Turn-1 message into a concise 4-6 word summary title."""
    cleaned = re.sub(r'\s+', ' ', first_message).strip()
    if not cleaned:
        return 'New chat'
    words = [word.strip('.,!?;:"\'()[]{}') for word in cleaned.split(' ')]
    words = [word for word in words if word]
    if not words:
        return 'New chat'
    summary_words = words[:6]
    title = ' '.join(summary_words)
    if len(title) > 60:
        title = title[:57].rstrip() + '...'
    return title[0].upper() + title[1:] if len(title) > 1 else title.upper()
