# assistant/quotas.py
from datetime import date

from django.core.cache import cache
from django.http import HttpRequest

from assistant.exceptions import QuotaExceededError

QUOTA_TTL_SECONDS = 24 * 60 * 60  # 24 hours


def get_client_ip(request: HttpRequest) -> str:
    """Extracts the client IP (respecting reverse-proxy X-Forwarded-For)."""
    forwarded_for = request.META.get("HTTP_X_FORWARDED_FOR", "")
    if forwarded_for:
        return forwarded_for.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR", "unknown")


def _quota_keys(action: str, session_key: str, client_ip: str) -> tuple[str, str]:
    today = date.today().isoformat()
    return (
        f"quota:{action}:{today}:session:{session_key}",
        f"quota:{action}:{today}:ip:{client_ip}",
    )


def get_remaining_quota(
    *,
    action: str,
    session_key: str,
    client_ip: str,
    limit: int,
) -> int:
    session_cache_key, ip_cache_key = _quota_keys(action, session_key, client_ip)
    used = max(
        int(cache.get(session_cache_key, 0)),
        int(cache.get(ip_cache_key, 0)),
    )
    return max(0, limit - used)


def consume_daily_quota(
    *,
    action: str,
    session_key: str,
    client_ip: str,
    limit: int,
) -> int:
    """
    Enforces and consumes 1 unit of daily quota for both session and IP.
    Returns remaining quota or raises QuotaExceededError.
    """
    session_cache_key, ip_cache_key = _quota_keys(action, session_key, client_ip)
    session_used = int(cache.get(session_cache_key, 0))
    ip_used = int(cache.get(ip_cache_key, 0))

    if session_used >= limit or ip_used >= limit:
        raise QuotaExceededError(
            f"Daily limit reached ({limit}/{limit}) for {action.replace('_', ' ')}. "
            "Please try again tomorrow."
        )

    for key in (session_cache_key, ip_cache_key):
        if cache.add(key, 1, timeout=QUOTA_TTL_SECONDS) is False:
            cache.incr(key)

    return max(0, limit - (max(session_used, ip_used) + 1))
