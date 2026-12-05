"""Pure-Python Pluggable LLM Provider Factory (ADR 0004)."""

from collections.abc import Mapping, Sequence
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import os
from typing import Any

from langchain_core.language_models.chat_models import BaseChatModel

_PROVIDER_BASE_URLS: dict[str, str] = {
    'Groq': 'https://api.groq.com/openai/v1',
    'xAI': 'https://api.xai.com/v1',
}

_USD_QUANTUM = Decimal('0.000001')
_ONE_MILLION = Decimal('1000000')
_DEFAULT_PRICING_PER_1M: tuple[Decimal, Decimal] = (Decimal('0.50'), Decimal('1.50'))
_MODEL_PRICING_PER_1M: dict[str, tuple[Decimal, Decimal]] = {
    'gemini-2.5-flash': (Decimal('0.15'), Decimal('0.60')),
    'gemini-2.5-pro': (Decimal('1.25'), Decimal('10.00')),
    'groq-llama-3.3-70b': (Decimal('0.59'), Decimal('0.79')),
    'grok-2': (Decimal('2.00'), Decimal('10.00')),
    'openai-gpt-4o': (Decimal('2.50'), Decimal('10.00')),
    'gpt-4o-mini': (Decimal('0.15'), Decimal('0.60')),
}
_DEFAULT_IMAGE_GENERATION_COST_USD = Decimal('0.040000')
FREE_IMAGE_PROVIDERS: tuple[str, ...] = ('local', 'ollama', 'mock', 'free')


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


def is_local_zero_cost_profile(model_profile: Mapping[str, Any] | None) -> bool:
    """Return True for $0.00 local Model Profiles (e.g., Ollama)."""
    if not model_profile:
        return False
    tier = str(model_profile.get('tier') or '').lower()
    runtime = str(model_profile.get('runtime') or '').lower()
    model_id = str(model_profile.get('id') or '').lower()
    return tier == 'local' or runtime == 'ollama' or model_id.startswith('ollama/')


def extract_chunk_usage(chunk: Any) -> tuple[int, int]:
    """Extract (input_tokens, output_tokens) from LangChain chunk usage/response metadata."""
    usage = getattr(chunk, 'usage_metadata', None)
    if not isinstance(usage, Mapping):
        resp_meta = getattr(chunk, 'response_metadata', None)
        if isinstance(resp_meta, Mapping):
            usage = resp_meta.get('token_usage') or resp_meta.get('usage')
    if not isinstance(usage, Mapping):
        return 0, 0
    in_tok = usage.get('input_tokens') if usage.get('input_tokens') is not None else usage.get('prompt_tokens')
    out_tok = usage.get('output_tokens') if usage.get('output_tokens') is not None else usage.get('completion_tokens')
    return max(0, int(in_tok or 0)), max(0, int(out_tok or 0))


def estimate_tokens_from_text(text: str) -> int:
    """Deterministic ~4 chars/token fallback estimator when provider usage metadata is absent."""
    cleaned = str(text or '')
    if not cleaned:
        return 0
    return max(1, (len(cleaned) + 3) // 4)


def estimate_messages_tokens(messages: Sequence[Any]) -> int:
    """Estimate prompt token count across LangChain message objects."""
    total_chars = 0
    for msg in messages:
        content = getattr(msg, 'content', '')
        if isinstance(content, str):
            total_chars += len(content)
        elif isinstance(content, list):
            for item in content:
                if isinstance(item, Mapping) and isinstance(item.get('text'), str):
                    total_chars += len(item['text'])
                elif isinstance(item, str):
                    total_chars += len(item)
    if total_chars <= 0:
        return 0
    return max(1, (total_chars + 3) // 4)


def _parse_decimal(value: Any, default: Decimal) -> Decimal:
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        return default


def calculate_token_cost_usd(
    model_profile: Mapping[str, Any] | None,
    *,
    input_tokens: int,
    output_tokens: int,
) -> Decimal:
    """Compute canonical USD cost from ModelProfile pricing or curated model rates."""
    if is_local_zero_cost_profile(model_profile):
        return Decimal('0.000000')
    if input_tokens <= 0 and output_tokens <= 0:
        return Decimal('0.000000')

    model_id = str((model_profile or {}).get('id') or '').strip()
    default_in, default_out = _MODEL_PRICING_PER_1M.get(model_id, _DEFAULT_PRICING_PER_1M)
    pricing = (model_profile or {}).get('pricing')
    if isinstance(pricing, Mapping):
        in_rate = _parse_decimal(pricing.get('input_per_1m_usd'), default_in)
        out_rate = _parse_decimal(pricing.get('output_per_1m_usd'), default_out)
    else:
        in_rate, out_rate = default_in, default_out

    raw_cost = (Decimal(max(0, input_tokens)) * in_rate + Decimal(max(0, output_tokens)) * out_rate) / _ONE_MILLION
    quantized = raw_cost.quantize(_USD_QUANTUM, rounding=ROUND_HALF_UP)
    if quantized <= Decimal('0'):
        return _USD_QUANTUM
    return quantized


def calculate_image_cost_usd(image_result: Mapping[str, Any] | None) -> Decimal:
    """Compute canonical USD cost for an Image Gen result."""
    if not isinstance(image_result, Mapping):
        return Decimal('0.000000')
    if image_result.get('cost_usd') is not None:
        return max(Decimal('0.000000'), _parse_decimal(image_result.get('cost_usd'), Decimal('0.000000'))).quantize(
            _USD_QUANTUM, rounding=ROUND_HALF_UP
        )
    artifact = image_result.get('artifact')
    if not isinstance(artifact, Mapping):
        return Decimal('0.000000')
    provider = str(image_result.get('provider') or artifact.get('provider') or '').strip().lower()
    if provider in FREE_IMAGE_PROVIDERS:
        return Decimal('0.000000')
    return _DEFAULT_IMAGE_GENERATION_COST_USD
