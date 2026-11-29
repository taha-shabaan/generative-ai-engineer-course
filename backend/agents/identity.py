import uuid
from datetime import timedelta
from typing import Optional, Tuple

from django.conf import settings
from django.core.signing import BadSignature, Signer
from django.utils import timezone

from agents.models import HubUser

VISITOR_COOKIE_NAME = 'hub_visitor_id'
VISITOR_COOKIE_MAX_AGE = 30 * 24 * 60 * 60  # 30 days
VISITOR_SIGNER_SALT = 'hub.visitor.identity'

GUEST_TURNS_LIMIT = 15
GUEST_THREADS_LIMIT = 5
GUEST_WINDOW_HOURS = 24


def _get_signer() -> Signer:
    return Signer(salt=VISITOR_SIGNER_SALT)


def sign_visitor_id(visitor_id: str) -> str:
    return _get_signer().sign(visitor_id)


def unsign_visitor_id(signed_value: str) -> Optional[str]:
    try:
        raw = _get_signer().unsign(signed_value)
    except BadSignature:
        return None
    if not raw.startswith('vis_'):
        return None
    return raw


def _refresh_guest_window_if_expired(hub_user: HubUser) -> None:
    now = timezone.now()
    if now - hub_user.turns_window_started_at >= timedelta(hours=GUEST_WINDOW_HOURS):
        hub_user.turns_used_24h = 0
        hub_user.turns_window_started_at = now
        hub_user.save(update_fields=['turns_used_24h', 'turns_window_started_at', 'last_active_at'])


def resolve_or_create_visitor(request) -> Tuple[HubUser, Optional[str]]:
    """
    Resolve an existing HubUser from the signed `hub_visitor_id` cookie, or
    provision a new Guest Sandbox HubUser and return the signed cookie to set.
    """
    raw_cookie = request.COOKIES.get(VISITOR_COOKIE_NAME)
    if raw_cookie:
        visitor_id = unsign_visitor_id(raw_cookie)
        if visitor_id:
            hub_user = HubUser.objects.filter(visitor_id=visitor_id).first()
            if hub_user is not None:
                _refresh_guest_window_if_expired(hub_user)
                return hub_user, None

    new_visitor_id = f'vis_{uuid.uuid4().hex}'
    hub_user = HubUser.objects.create(
        owner_type=HubUser.OWNER_PUBLIC,
        visitor_id=new_visitor_id,
    )
    return hub_user, sign_visitor_id(new_visitor_id)


def build_auth_me_payload(hub_user: HubUser) -> dict:
    """Serialize HubUser into the AuthMeDto contract."""
    is_public = hub_user.owner_type == HubUser.OWNER_PUBLIC
    threads_rel = getattr(hub_user, 'threads', None)
    threads_used = threads_rel.count() if threads_rel is not None else 0

    return {
        'owner_type': hub_user.owner_type,
        'owner_id': hub_user.visitor_id if is_public and hub_user.visitor_id else str(hub_user.id),
        'display_name': hub_user.display_name or None,
        'email': hub_user.email or None,
        'avatar_url': hub_user.avatar_url or None,
        'quota': {
            'turns_used': hub_user.turns_used_24h,
            'turns_limit': GUEST_TURNS_LIMIT,
            'threads_used': threads_used,
            'threads_limit': GUEST_THREADS_LIMIT,
            'window_hours': GUEST_WINDOW_HOURS,
        }
        if is_public
        else None,
    }


def attach_visitor_cookie(response, signed_cookie_value: Optional[str]) -> None:
    if not signed_cookie_value:
        return
    response.set_cookie(
        key=VISITOR_COOKIE_NAME,
        value=signed_cookie_value,
        max_age=VISITOR_COOKIE_MAX_AGE,
        httponly=True,
        samesite='Lax',
        secure=not settings.DEBUG,
    )
