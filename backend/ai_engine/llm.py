"""Pure-Python Pluggable LLM Provider Factory (ADR 0004)."""

from collections.abc import Mapping
import os
from typing import Any

from langchain_core.language_models.chat_models import BaseChatModel

_PROVIDER_BASE_URLS: dict[str, str] = {
    'Groq': 'https://api.groq.com/openai/v1',
    'xAI': 'https://api.xai.com/v1',
}


def create_chat_model(model_profile: Mapping[str, Any]) -> BaseChatModel:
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


def extract_chunk_text(chunk: Any) -> str:
    """Extract normalized text delta from a LangChain AIMessageChunk."""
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
