import json
import os
import re
import urllib.error
import urllib.request
from datetime import datetime, timezone
from typing import Any

from django.core.cache import cache

LOCAL_MODELS_CACHE_KEY = 'agents:local_models_catalog:v1'
LOCAL_MODELS_CACHE_TTL_SECONDS = 30
LOCAL_PROBE_TIMEOUT_SECONDS = 1.5

CLOUD_MODEL_DEFINITIONS: tuple[dict[str, Any], ...] = (
    {
        'id': 'gemini-2.5-flash',
        'name': 'Gemini 2.5 Flash',
        'provider': 'Google',
        'tier': 'cloud',
        'runtime': 'cloud',
        'env_keys': ('GEMINI_API_KEY', 'GOOGLE_API_KEY'),
        'capabilities': {'tools': True, 'vision': True, 'fast': True, 'reasoning': False},
        'context_window': '1M',
        'badge': 'Default',
    },
    {
        'id': 'gemini-2.5-pro',
        'name': 'Gemini 2.5 Pro',
        'provider': 'Google',
        'tier': 'cloud',
        'runtime': 'cloud',
        'env_keys': ('GEMINI_API_KEY', 'GOOGLE_API_KEY'),
        'capabilities': {'tools': True, 'vision': True, 'fast': False, 'reasoning': True},
        'context_window': '1M',
    },
    {
        'id': 'groq-llama-3.3-70b',
        'name': 'Llama 3.3 70B',
        'provider': 'Groq',
        'tier': 'cloud',
        'runtime': 'cloud',
        'env_keys': ('GROQ_API_KEY',),
        'capabilities': {'tools': True, 'vision': False, 'fast': True, 'reasoning': False},
        'context_window': '128K',
    },
    {
        'id': 'grok-2',
        'name': 'Grok 2',
        'provider': 'xAI',
        'tier': 'cloud',
        'runtime': 'cloud',
        'env_keys': ('XAI_API_KEY', 'GROK_API_KEY'),
        'capabilities': {'tools': True, 'vision': True, 'fast': False, 'reasoning': False},
        'context_window': '128K',
    },
    {
        'id': 'openai-gpt-4o',
        'name': 'GPT-4o',
        'provider': 'OpenAI',
        'tier': 'cloud',
        'runtime': 'cloud',
        'env_keys': ('OPENAI_API_KEY',),
        'capabilities': {'tools': True, 'vision': True, 'fast': False, 'reasoning': False},
        'context_window': '128K',
    },
)

_LLAMA_TOOL_PATTERN = re.compile(r'^llama3\.[1-9]|^llama4')


def _has_any_env_key(keys: tuple[str, ...]) -> bool:
    return any(bool(os.environ.get(key, '').strip()) for key in keys)


def build_cloud_catalog() -> list[dict[str, Any]]:
    """Build curated Cloud Model Profile list with availability derived from server env keys."""
    profiles: list[dict[str, Any]] = []
    for entry in CLOUD_MODEL_DEFINITIONS:
        profile: dict[str, Any] = {
            'id': entry['id'],
            'name': entry['name'],
            'provider': entry['provider'],
            'tier': entry['tier'],
            'runtime': entry['runtime'],
            'available': _has_any_env_key(entry['env_keys']),
            'capabilities': dict(entry['capabilities']),
            'context_window': entry['context_window'],
        }
        if 'badge' in entry:
            profile['badge'] = entry['badge']
        profiles.append(profile)
    return profiles


def _load_local_model_overrides() -> dict[str, dict[str, bool]]:
    raw = os.environ.get('ENV_LOCAL_MODEL_OVERRIDES', '').strip()
    if not raw:
        return {}
    try:
        parsed = json.loads(raw)
        if isinstance(parsed, dict):
            return {
                str(k): v for k, v in parsed.items() if isinstance(v, dict)
            }
    except ValueError:
        return {}
    return {}


def classify_local_model_capabilities(
    model_name: str,
    full_id: str,
    overrides: dict[str, dict[str, bool]],
) -> dict[str, bool]:
    """Infer capabilities from prefix/pattern rules, then apply ENV_LOCAL_MODEL_OVERRIDES."""
    normalized = model_name.lower()
    if '-vl' in normalized or normalized.startswith('llava'):
        caps = {'tools': True, 'vision': True, 'fast': False, 'reasoning': False}
    elif normalized.startswith('deepseek-r1'):
        caps = {'tools': False, 'vision': False, 'fast': False, 'reasoning': True}
    elif (
        normalized.startswith('qwen2.5')
        or _LLAMA_TOOL_PATTERN.match(normalized) is not None
        or normalized.startswith('mistral')
    ):
        caps = {'tools': True, 'vision': False, 'fast': False, 'reasoning': False}
    else:
        caps = {'tools': False, 'vision': False, 'fast': False, 'reasoning': False}

    override = overrides.get(full_id) or overrides.get(model_name)
    if override:
        for key in ('tools', 'vision', 'fast', 'reasoning'):
            if key in override:
                caps[key] = bool(override[key])
    return caps


def _fetch_json(url: str) -> dict[str, Any]:
    req = urllib.request.Request(url, headers={'Accept': 'application/json'})
    with urllib.request.urlopen(req, timeout=LOCAL_PROBE_TIMEOUT_SECONDS) as resp:
        return json.loads(resp.read().decode('utf-8'))


def _probe_local_runtime(base_url: str) -> dict[str, Any]:
    overrides = _load_local_model_overrides()
    cached_at = datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z')

    # Try Ollama /api/tags first
    try:
        data = _fetch_json(f'{base_url}/api/tags')
        models_raw = data.get('models')
        if isinstance(models_raw, list):
            local_profiles = []
            for item in models_raw:
                name = str(item.get('name', '')).strip()
                if not name:
                    continue
                full_id = f'ollama/{name}'
                local_profiles.append(
                    {
                        'id': full_id,
                        'name': name,
                        'provider': 'Ollama',
                        'tier': 'local',
                        'runtime': 'ollama',
                        'available': True,
                        'capabilities': classify_local_model_capabilities(name, full_id, overrides),
                        'context_window': '32K',
                    }
                )
            return {
                'local': local_profiles,
                'local_runtime': {
                    'status': 'online',
                    'engine': 'ollama',
                    'cached_at': cached_at,
                },
            }
    except (urllib.error.URLError, TimeoutError, ValueError, OSError):
        pass

    # Fallback to OpenAI-compatible /v1/models (LM Studio / vLLM)
    try:
        data = _fetch_json(f'{base_url}/v1/models')
        models_raw = data.get('data')
        if isinstance(models_raw, list):
            engine = 'lmstudio' if ':1234' in base_url else 'vllm'
            provider = 'LM Studio' if engine == 'lmstudio' else 'vLLM'
            local_profiles = []
            for item in models_raw:
                model_id = str(item.get('id', '')).strip()
                if not model_id:
                    continue
                local_profiles.append(
                    {
                        'id': model_id,
                        'name': model_id,
                        'provider': provider,
                        'tier': 'local',
                        'runtime': engine,
                        'available': True,
                        'capabilities': classify_local_model_capabilities(model_id, model_id, overrides),
                        'context_window': '32K',
                    }
                )
            return {
                'local': local_profiles,
                'local_runtime': {
                    'status': 'online',
                    'engine': engine,
                    'cached_at': cached_at,
                },
            }
    except (urllib.error.URLError, TimeoutError, ValueError, OSError):
        pass

    return {
        'local': [],
        'local_runtime': {
            'status': 'offline',
            'engine': None,
            'cached_at': cached_at,
        },
    }


def get_models_catalog(force_refresh: bool = False) -> dict[str, Any]:
    """Return Cloud and Local Model Profiles along with 30s-cached local runtime status."""
    cloud = build_cloud_catalog()
    base_url = os.environ.get('ENV_LOCAL_LLM_BASE_URL', '').strip().rstrip('/')
    if not base_url:
        return {
            'cloud': cloud,
            'local': [],
            'local_runtime': {
                'status': 'offline',
                'engine': None,
                'cached_at': None,
            },
        }

    cache_key = f'{LOCAL_MODELS_CACHE_KEY}:{base_url}'
    if not force_refresh:
        cached = cache.get(cache_key)
        if cached is not None:
            return {
                'cloud': cloud,
                'local': cached['local'],
                'local_runtime': cached['local_runtime'],
            }

    probed = _probe_local_runtime(base_url)
    cache.set(cache_key, probed, timeout=LOCAL_MODELS_CACHE_TTL_SECONDS)
    return {
        'cloud': cloud,
        'local': probed['local'],
        'local_runtime': probed['local_runtime'],
    }


AGENT_CAPABILITY_REQUIREMENTS: dict[str, dict[str, bool]] = {
    'general': {'tools': False, 'vision': False},
    'weather': {'tools': True, 'vision': False},
    'email': {'tools': True, 'vision': False},
    'sheets': {'tools': True, 'vision': False},
    'food': {'tools': False, 'vision': True},
    'image': {'tools': False, 'vision': False},
    'coding': {'tools': True, 'vision': False},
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
