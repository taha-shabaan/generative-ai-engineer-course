"""Atomic Redis multi-currency Budget Cap enforcement, FX rate cache, and Ollama exemption."""

from __future__ import annotations

import json
import threading
import urllib.error
import urllib.request
from collections.abc import Mapping
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Any

import redis
import structlog
from django.conf import settings
from django.core.cache import cache

_logger = structlog.get_logger('agents.budget')

MICROS_PER_USD = 1_000_000
DAILY_TTL_SECONDS = 2 * 24 * 60 * 60
MONTHLY_TTL_SECONDS = 35 * 24 * 60 * 60
FX_CACHE_KEY = 'fx:rates:USD'
FX_CACHE_TTL_SECONDS = 25 * 60 * 60

CHECK_AND_RESERVE_LUA = """
local ud_key = KEYS[1]
local um_key = KEYS[2]
local gd_key = KEYS[3]
local gm_key = KEYS[4]

local reserve = tonumber(ARGV[1])
local ud_cap = tonumber(ARGV[2])
local um_cap = tonumber(ARGV[3])
local gd_cap = tonumber(ARGV[4])
local gm_cap = tonumber(ARGV[5])
local daily_ttl = tonumber(ARGV[6])
local monthly_ttl = tonumber(ARGV[7])

local ud = tonumber(redis.call('GET', ud_key) or '0')
local um = tonumber(redis.call('GET', um_key) or '0')
local gd = tonumber(redis.call('GET', gd_key) or '0')
local gm = tonumber(redis.call('GET', gm_key) or '0')

local function exceeded(cur, cap)
  if cap <= 0 then
    return true
  end
  if reserve == 0 then
    return cur >= cap
  end
  return (cur + reserve) > cap
end

if exceeded(ud, ud_cap) then
  return {0, 'user_daily', ud, um, gd, gm}
end
if exceeded(um, um_cap) then
  return {0, 'user_monthly', ud, um, gd, gm}
end
if exceeded(gd, gd_cap) then
  return {0, 'global_daily', ud, um, gd, gm}
end
if exceeded(gm, gm_cap) then
  return {0, 'global_monthly', ud, um, gd, gm}
end

if reserve > 0 then
  ud = redis.call('INCRBY', ud_key, reserve)
  if redis.call('TTL', ud_key) < 0 then redis.call('EXPIRE', ud_key, daily_ttl) end
  um = redis.call('INCRBY', um_key, reserve)
  if redis.call('TTL', um_key) < 0 then redis.call('EXPIRE', um_key, monthly_ttl) end
  gd = redis.call('INCRBY', gd_key, reserve)
  if redis.call('TTL', gd_key) < 0 then redis.call('EXPIRE', gd_key, daily_ttl) end
  gm = redis.call('INCRBY', gm_key, reserve)
  if redis.call('TTL', gm_key) < 0 then redis.call('EXPIRE', gm_key, monthly_ttl) end
end

return {1, '', ud, um, gd, gm}
"""

SETTLE_SPEND_LUA = """
local delta = tonumber(ARGV[1])
local daily_ttl = tonumber(ARGV[2])
local monthly_ttl = tonumber(ARGV[3])

for i, key in ipairs(KEYS) do
  local cur = tonumber(redis.call('GET', key) or '0')
  local next_val = cur + delta
  if next_val < 0 then
    next_val = 0
  end
  redis.call('SET', key, tostring(next_val))
  if redis.call('TTL', key) < 0 then
    local ttl = (i == 1 or i == 3) and daily_ttl or monthly_ttl
    redis.call('EXPIRE', key, ttl)
  end
end
return 1
"""


class BudgetExceededError(Exception):
    """Raised when a user or global canonical USD Budget Cap is exhausted."""

    def __init__(
        self,
        *,
        breached_scope: str,
        budget_snapshot: dict[str, Any],
        message: str | None = None,
    ) -> None:
        self.breached_scope = breached_scope
        self.budget_snapshot = budget_snapshot
        super().__init__(
            message or f'Cloud budget cap exceeded ({breached_scope}). Switch to a $0.00 local Ollama model to continue.'
        )


def build_budget_exceeded_payload(
    exc: BudgetExceededError,
    *,
    suggested_fallback_model_id: str | None = None,
) -> dict[str, Any]:
    """Build the canonical 402 BUDGET_CAP_EXCEEDED error payload shared by TurnRunner and views."""
    return {
        'code': 'BUDGET_CAP_EXCEEDED',
        'message': str(exc),
        'status': 402,
        'error_class': 'permanent',
        'suggested_fallback_model_id': suggested_fallback_model_id,
        'extra': {
            'budget': exc.budget_snapshot,
            'breached_scope': exc.breached_scope,
        },
    }


def _to_micros(amount: Decimal | float | int | str) -> int:
    try:
        dec = Decimal(str(amount))
    except (InvalidOperation, ValueError):
        return 0
    return max(0, int((dec * MICROS_PER_USD).to_integral_value()))


def _micros_to_usd(micros: int) -> float:
    return round(max(0, int(micros)) / MICROS_PER_USD, 6)


def _utc_day_month() -> tuple[str, str]:
    now = datetime.now(timezone.utc)
    return now.strftime('%Y-%m-%d'), now.strftime('%Y-%m')


def _budget_keys(user_id: str, day_str: str | None = None, month_str: str | None = None) -> tuple[str, str, str, str]:
    d, m = _utc_day_month()
    day = day_str or d
    month = month_str or m
    return (
        f'budget:user:{user_id}:daily:{day}',
        f'budget:user:{user_id}:monthly:{month}',
        f'budget:global:daily:{day}',
        f'budget:global:monthly:{month}',
    )


def _budget_caps_micros() -> tuple[int, int, int, int]:
    return (
        _to_micros(getattr(settings, 'BUDGET_USER_DAILY_USD', 5.0)),
        _to_micros(getattr(settings, 'BUDGET_USER_MONTHLY_USD', 50.0)),
        _to_micros(getattr(settings, 'BUDGET_GLOBAL_DAILY_USD', 100.0)),
        _to_micros(getattr(settings, 'BUDGET_GLOBAL_MONTHLY_USD', 1000.0)),
    )


class _InMemoryBudgetStore:
    """Thread-safe in-memory atomic fallback when ENV_REDIS_URL is not configured."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._values: dict[str, int] = {}

    def clear(self) -> None:
        with self._lock:
            self._values.clear()

    def get_many(self, keys: tuple[str, ...]) -> list[int]:
        with self._lock:
            return [self._values.get(k, 0) for k in keys]

    def set_many(self, mapping: dict[str, int]) -> None:
        with self._lock:
            for k, v in mapping.items():
                self._values[k] = max(0, int(v))

    def check_and_reserve(
        self,
        keys: tuple[str, str, str, str],
        caps: tuple[int, int, int, int],
        reserve_micros: int,
    ) -> tuple[bool, str, list[int]]:
        with self._lock:
            vals = [self._values.get(k, 0) for k in keys]
            scope_names = ('user_daily', 'user_monthly', 'global_daily', 'global_monthly')
            for idx, (cur, cap) in enumerate(zip(vals, caps)):
                if cap <= 0 or (reserve_micros == 0 and cur >= cap) or (cur + reserve_micros > cap):
                    return False, scope_names[idx], vals

            if reserve_micros > 0:
                new_vals: list[int] = []
                for key, cur in zip(keys, vals):
                    updated = cur + reserve_micros
                    self._values[key] = updated
                    new_vals.append(updated)
                return True, '', new_vals
            return True, '', vals

    def settle(self, keys: tuple[str, str, str, str], delta_micros: int) -> None:
        with self._lock:
            for key in keys:
                cur = self._values.get(key, 0)
                self._values[key] = max(0, cur + delta_micros)


_memory_store = _InMemoryBudgetStore()


def reset_budget_store() -> None:
    """Clear in-memory budget counters and FX cache (for tests)."""
    _memory_store.clear()
    cache.delete(FX_CACHE_KEY)


def get_redis_client() -> redis.Redis | None:
    """Return a Redis client if ENV_REDIS_URL/REDIS_URL is configured, else None."""
    redis_url = str(getattr(settings, 'REDIS_URL', '') or '').strip()
    if not redis_url:
        return None
    return redis.Redis.from_url(redis_url, decode_responses=True)


def is_local_zero_cost_model(model_profile: dict[str, Any] | None) -> bool:
    """Return True for $0.00 local Model Profiles (e.g., Ollama) exempt from cloud Budget Caps."""
    if not model_profile:
        return False
    tier = str(model_profile.get('tier') or '').lower()
    runtime = str(model_profile.get('runtime') or '').lower()
    model_id = str(model_profile.get('id') or '').lower()
    return tier == 'local' or runtime == 'ollama' or model_id.startswith('ollama/')


def find_ollama_fallback(
    catalog: dict[str, Any],
    *,
    requires_tools: bool = False,
    requires_vision: bool = False,
) -> str | None:
    """Find an available $0.00 local Ollama Model Profile from the catalog."""
    if catalog.get('local_runtime', {}).get('status') != 'online':
        return None
    local_models = [
        m for m in catalog.get('local', [])
        if m.get('available', False) and (
            str(m.get('runtime', '')).lower() == 'ollama'
            or str(m.get('id', '')).lower().startswith('ollama/')
        )
    ]
    if not local_models:
        return None
    for model in local_models:
        caps = model.get('capabilities', {})
        if requires_tools and not caps.get('tools', False):
            continue
        if requires_vision and not caps.get('vision', False):
            continue
        return str(model['id'])
    return str(local_models[0]['id'])


def parse_positive_float_map(
    raw: Mapping[Any, Any] | None,
    *,
    base: dict[str, float] | None = None,
    force_usd_one: bool = True,
) -> dict[str, float]:
    """Parse a mapping of currency codes to positive floats, skipping invalid entries."""
    result = dict(base) if base is not None else {}
    if isinstance(raw, Mapping):
        for key, val in raw.items():
            try:
                num = float(val)
                if num > 0:
                    code = str(key).strip().upper()
                    if code:
                        result[code] = num
            except (TypeError, ValueError):
                continue
    if force_usd_one:
        result['USD'] = 1.0
    return result


def _static_fx_rates() -> dict[str, float]:
    configured = getattr(settings, 'FX_STATIC_RATES', None)
    return parse_positive_float_map(configured, base={'USD': 1.0, 'EGP': 50.0})


def _enabled_currencies() -> list[str]:
    configured = getattr(settings, 'FX_ENABLED_CURRENCIES', None)
    if isinstance(configured, (list, tuple)) and configured:
        currencies = [str(c).strip().upper() for c in configured if str(c).strip()]
    else:
        currencies = ['USD', 'EGP']
    if 'USD' not in currencies:
        currencies.insert(0, 'USD')
    return currencies


def get_fx_rates() -> tuple[dict[str, float], str]:
    """Return (rates_by_currency, source) from Redis FX cache or static fallback."""
    static_rates = _static_fx_rates()
    client = get_redis_client()
    cached_raw: Any = None
    if client is not None:
        try:
            cached_raw = client.get(FX_CACHE_KEY)
        except Exception as exc:
            _logger.warning('fx.redis_read_failed', str_error_message=str(exc))
    else:
        cached_raw = cache.get(FX_CACHE_KEY)

    if cached_raw:
        try:
            parsed = json.loads(cached_raw) if isinstance(cached_raw, str) else cached_raw
            if isinstance(parsed, dict) and parsed:
                return parse_positive_float_map(parsed, base=static_rates), 'redis'
        except ValueError as exc:
            _logger.warning('fx.cache_parse_failed', str_error_message=str(exc))

    return static_rates, 'static_fallback'


def sync_fx_rates_to_cache(
    *,
    fetcher: Any | None = None,
) -> dict[str, Any]:
    """Fetch latest USD FX rates into Redis/cache, falling back to static rates on error."""
    static_rates = _static_fx_rates()
    api_url = str(getattr(settings, 'FX_API_URL', '') or '').strip()
    rates = dict(static_rates)
    source = 'static_fallback'

    if api_url:
        try:
            if fetcher is not None:
                payload = fetcher(api_url)
            else:
                req = urllib.request.Request(api_url, headers={'Accept': 'application/json'})
                with urllib.request.urlopen(req, timeout=5.0) as resp:
                    payload = json.loads(resp.read().decode('utf-8'))
            raw_rates = payload.get('rates') if isinstance(payload, dict) else None
            if isinstance(raw_rates, dict):
                rates = parse_positive_float_map(raw_rates, base=rates)
                source = 'external_api'
        except (urllib.error.URLError, TimeoutError, ValueError, OSError, Exception) as exc:
            _logger.warning(
                'fx.sync_fallback_static',
                str_error_message=str(exc) or 'FX API unavailable',
            )

    serialized = json.dumps(rates)
    client = get_redis_client()
    if client is not None:
        try:
            client.setex(FX_CACHE_KEY, FX_CACHE_TTL_SECONDS, serialized)
        except Exception as exc:
            _logger.warning('fx.redis_write_failed', str_error_message=str(exc))
    else:
        cache.set(FX_CACHE_KEY, serialized, timeout=FX_CACHE_TTL_SECONDS)

    return {
        'source': source,
        'rates': {c: rates.get(c, 1.0) for c in _enabled_currencies() if c in rates},
    }


def _format_currency(amount: float, currency: str) -> str:
    if currency == 'USD':
        return f'${amount:,.2f}'
    return f'{currency} {amount:,.2f}'


def _build_scope_breakdown(
    *,
    spent_micros: int,
    cap_micros: int,
    rates: dict[str, float],
    currencies: list[str],
) -> dict[str, Any]:
    spent_usd = _micros_to_usd(spent_micros)
    cap_usd = _micros_to_usd(cap_micros)
    remaining_usd = round(max(0.0, cap_usd - spent_usd), 6)
    percent_used = round((spent_usd / cap_usd) * 100.0, 2) if cap_usd > 0 else 100.0

    currency_map: dict[str, dict[str, Any]] = {}
    for code in currencies:
        rate = rates.get(code)
        if rate is None:
            continue
        c_spent = round(spent_usd * rate, 4)
        c_cap = round(cap_usd * rate, 4)
        c_rem = round(remaining_usd * rate, 4)
        currency_map[code] = {
            'rate': rate,
            'spent': c_spent,
            'cap': c_cap,
            'remaining': c_rem,
            'formatted_spent': _format_currency(c_spent, code),
            'formatted_cap': _format_currency(c_cap, code),
            'formatted_remaining': _format_currency(c_rem, code),
        }

    return {
        'spent_usd': spent_usd,
        'cap_usd': cap_usd,
        'remaining_usd': remaining_usd,
        'percent_used': percent_used,
        'exceeded': cap_micros <= 0 or spent_micros >= cap_micros,
        'currencies': currency_map,
    }


def _read_spend_micros(keys: tuple[str, str, str, str]) -> list[int]:
    client = get_redis_client()
    if client is not None:
        try:
            raw_vals = client.mget(list(keys))
            return [int(v or 0) for v in raw_vals]
        except Exception as exc:
            _logger.warning('budget.redis_read_failed', str_error_message=str(exc))
    return _memory_store.get_many(keys)


def build_budget_snapshot(
    *,
    user_id: str,
    spend_micros: list[int] | None = None,
) -> dict[str, Any]:
    """Build canonical USD + multi-currency budget snapshot for a user and global caps."""
    keys = _budget_keys(user_id)
    caps = _budget_caps_micros()
    vals = spend_micros if spend_micros is not None else _read_spend_micros(keys)
    rates, fx_source = get_fx_rates()
    currencies = _enabled_currencies()

    return {
        'canonical_currency': 'USD',
        'enabled_currencies': [c for c in currencies if c in rates],
        'fx_rates': {c: rates[c] for c in currencies if c in rates},
        'fx_source': fx_source,
        'user_daily': _build_scope_breakdown(
            spent_micros=vals[0], cap_micros=caps[0], rates=rates, currencies=currencies
        ),
        'user_monthly': _build_scope_breakdown(
            spent_micros=vals[1], cap_micros=caps[1], rates=rates, currencies=currencies
        ),
        'global_daily': _build_scope_breakdown(
            spent_micros=vals[2], cap_micros=caps[2], rates=rates, currencies=currencies
        ),
        'global_monthly': _build_scope_breakdown(
            spent_micros=vals[3], cap_micros=caps[3], rates=rates, currencies=currencies
        ),
    }


def check_and_reserve_budget(
    *,
    user_id: str,
    estimated_usd: Decimal | float | None = None,
) -> Decimal:
    """Atomically check user/global daily+monthly USD caps and reserve estimated_usd."""
    est = (
        Decimal(str(estimated_usd))
        if estimated_usd is not None
        else Decimal(str(getattr(settings, 'BUDGET_ESTIMATED_TURN_USD', 0.001)))
    )
    reserve_micros = _to_micros(est)
    keys = _budget_keys(user_id)
    caps = _budget_caps_micros()

    client = get_redis_client()
    if client is not None:
        try:
            script = client.register_script(CHECK_AND_RESERVE_LUA)
            res = script(
                keys=list(keys),
                args=[
                    reserve_micros,
                    caps[0],
                    caps[1],
                    caps[2],
                    caps[3],
                    DAILY_TTL_SECONDS,
                    MONTHLY_TTL_SECONDS,
                ],
            )
            allowed = int(res[0]) == 1
            breached_scope = str(res[1] or '')
            vals = [int(v) for v in res[2:6]]
        except Exception as exc:
            _logger.warning('budget.redis_lua_failed', str_error_message=str(exc))
            allowed, breached_scope, vals = _memory_store.check_and_reserve(
                keys, caps, reserve_micros
            )
    else:
        allowed, breached_scope, vals = _memory_store.check_and_reserve(
            keys, caps, reserve_micros
        )

    if not allowed:
        snapshot = build_budget_snapshot(user_id=user_id, spend_micros=vals)
        raise BudgetExceededError(breached_scope=breached_scope, budget_snapshot=snapshot)

    return Decimal(reserve_micros) / Decimal(MICROS_PER_USD)


def settle_budget_spend(
    *,
    user_id: str,
    reserved_usd: Decimal | float,
    actual_usd: Decimal | float,
) -> None:
    """Reconcile reserved pre-flight USD against actual Run cost_usd."""
    delta_micros = _to_micros(actual_usd) - _to_micros(reserved_usd)
    if delta_micros == 0:
        return
    keys = _budget_keys(user_id)
    client = get_redis_client()
    if client is not None:
        try:
            script = client.register_script(SETTLE_SPEND_LUA)
            script(
                keys=list(keys),
                args=[delta_micros, DAILY_TTL_SECONDS, MONTHLY_TTL_SECONDS],
            )
            return
        except Exception as exc:
            _logger.warning('budget.redis_settle_failed', str_error_message=str(exc))
    _memory_store.settle(keys, delta_micros)


def record_budget_spend(*, user_id: str, amount_usd: Decimal | float) -> None:
    """Directly add USD spend to user and global daily/monthly counters."""
    settle_budget_spend(user_id=user_id, reserved_usd=Decimal('0'), actual_usd=amount_usd)


def sync_daily_spend_counters(
    *,
    day_str: str,
    month_str: str,
    per_user_daily_usd: dict[str, Decimal],
    global_daily_usd: Decimal,
    per_user_monthly_usd: dict[str, Decimal],
    global_monthly_usd: Decimal,
) -> None:
    """Overwrite Redis/in-memory spend counters from Postgres Run rollups."""
    updates: dict[str, int] = {
        f'budget:global:daily:{day_str}': _to_micros(global_daily_usd),
        f'budget:global:monthly:{month_str}': _to_micros(global_monthly_usd),
    }
    for uid, amt in per_user_daily_usd.items():
        updates[f'budget:user:{uid}:daily:{day_str}'] = _to_micros(amt)
    for uid, amt in per_user_monthly_usd.items():
        updates[f'budget:user:{uid}:monthly:{month_str}'] = _to_micros(amt)

    client = get_redis_client()
    if client is not None:
        try:
            pipe = client.pipeline()
            for key, val in updates.items():
                ttl = DAILY_TTL_SECONDS if ':daily:' in key else MONTHLY_TTL_SECONDS
                pipe.setex(key, ttl, str(val))
            pipe.execute()
            return
        except Exception as exc:
            _logger.warning('budget.redis_sync_failed', str_error_message=str(exc))
    _memory_store.set_many(updates)
