import base64
import hashlib
import hmac
import json
import os
import time
import urllib.request
import uuid
from datetime import timedelta
from typing import Callable, Optional, Tuple

from django.conf import settings
from django.core.signing import BadSignature, Signer
from django.db import transaction
from django.db.models import F
from django.utils import timezone

from agents.commands import MergeGuestThreadsCommand
from agents.models import HubUser, Thread

VISITOR_COOKIE_NAME = 'hub_visitor_id'
VISITOR_COOKIE_MAX_AGE = 30 * 24 * 60 * 60  # 30 days
VISITOR_SIGNER_SALT = 'hub.visitor.identity'

OAUTH_SESSION_COOKIE_NAME = 'hub_oauth_session'
OAUTH_COOKIE_MAX_AGE = 7 * 24 * 60 * 60  # 7 days
OAUTH_SIGNER_SALT = 'hub.oauth.session'

GUEST_TURNS_LIMIT = 15
GUEST_THREADS_LIMIT = 5
GUEST_WINDOW_HOURS = 24


class OAuthVerificationError(Exception):
    """Raised when a Supabase Google OAuth JWT cannot be verified."""


class GuestQuotaExceededError(Exception):
    """Raised when a Guest Sandbox user exceeds thread or turn limits."""


JwksFetcher = Callable[[str], dict]


def _get_signer(salt: str = VISITOR_SIGNER_SALT) -> Signer:
    return Signer(salt=salt)


def sign_visitor_id(visitor_id: str) -> str:
    return _get_signer(VISITOR_SIGNER_SALT).sign(visitor_id)


def unsign_visitor_id(signed_value: str) -> Optional[str]:
    try:
        raw = _get_signer(VISITOR_SIGNER_SALT).unsign(signed_value)
    except BadSignature:
        return None
    if not raw.startswith('vis_'):
        return None
    return raw


def sign_oauth_session(user_id: str) -> str:
    return _get_signer(OAUTH_SIGNER_SALT).sign(user_id)


def unsign_oauth_session(signed_value: str) -> Optional[str]:
    try:
        raw = _get_signer(OAUTH_SIGNER_SALT).unsign(signed_value)
    except BadSignature:
        return None
    try:
        uuid.UUID(raw)
    except ValueError:
        return None
    return raw


def _b64url_decode(segment: str) -> bytes:
    padding = '=' * (-len(segment) % 4)
    return base64.urlsafe_b64decode(segment + padding)


def _get_supabase_jwt_secret() -> str:
    return (
        getattr(settings, 'SUPABASE_JWT_SECRET', '')
        or os.environ.get('ENV_SUPABASE_JWT_SECRET', '')
        or os.environ.get('SUPABASE_JWT_SECRET', '')
    )


def _verify_asymmetric_jwt(
    signing_input: bytes,
    signature: bytes,
    header: dict,
    jwks_fetcher: Optional[JwksFetcher] = None,
) -> None:
    """Verify RS256/ES256 JWT signature against Supabase JWKS; raise OAuthVerificationError on failure."""
    supabase_url = (
        getattr(settings, 'SUPABASE_URL', '')
        or os.environ.get('ENV_SUPABASE_URL', '')
        or os.environ.get('SUPABASE_URL', '')
    ).rstrip('/')
    if not supabase_url and jwks_fetcher is None:
        raise OAuthVerificationError(
            'SUPABASE_URL is not configured on the backend for JWKS verification.'
        )

    jwks_url = f'{supabase_url}/auth/v1/.well-known/jwks.json' if supabase_url else ''
    try:
        if jwks_fetcher is not None:
            jwks = jwks_fetcher(jwks_url)
        else:
            with urllib.request.urlopen(jwks_url, timeout=3.0) as resp:
                jwks = json.loads(resp.read().decode('utf-8'))
    except Exception as exc:
        raise OAuthVerificationError('Unable to fetch Supabase JWKS keys.') from exc

    kid = header.get('kid')
    alg = header.get('alg')
    keys = jwks.get('keys', [])
    matched = [k for k in keys if not kid or k.get('kid') == kid]
    if not matched:
        raise OAuthVerificationError('No matching JWKS key found for token.')

    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import ec, padding, utils
    from cryptography.hazmat.primitives.asymmetric.rsa import RSAPublicNumbers
    from cryptography.hazmat.primitives.asymmetric.ec import EllipticCurvePublicNumbers, SECP256R1

    for jwk in matched:
        try:
            kty = jwk.get('kty')
            if kty == 'RSA' and alg == 'RS256':
                n = int.from_bytes(_b64url_decode(jwk['n']), 'big')
                e = int.from_bytes(_b64url_decode(jwk['e']), 'big')
                pub_key = RSAPublicNumbers(e, n).public_key()
                pub_key.verify(signature, signing_input, padding.PKCS1v15(), hashes.SHA256())
                return
            if kty == 'EC' and alg == 'ES256':
                x = int.from_bytes(_b64url_decode(jwk['x']), 'big')
                y = int.from_bytes(_b64url_decode(jwk['y']), 'big')
                pub_key = EllipticCurvePublicNumbers(x, y, SECP256R1()).public_key()
                half = len(signature) // 2
                r = int.from_bytes(signature[:half], 'big')
                s = int.from_bytes(signature[half:], 'big')
                der_sig = utils.encode_dss_signature(r, s)
                pub_key.verify(der_sig, signing_input, ec.ECDSA(hashes.SHA256()))
                return
        except (InvalidSignature, KeyError, ValueError):
            continue
    raise OAuthVerificationError('Invalid JWT signature.')


def verify_supabase_jwt(
    token: str,
    jwks_fetcher: Optional[JwksFetcher] = None,
) -> dict:
    """Verify a Supabase Auth JWT and return its decoded claims."""
    if not token or not isinstance(token, str):
        raise OAuthVerificationError('Missing OAuth access token.')

    parts = token.strip().split('.')
    if len(parts) != 3:
        raise OAuthVerificationError('Malformed JWT.')

    header_b64, payload_b64, sig_b64 = parts
    try:
        header = json.loads(_b64url_decode(header_b64).decode('utf-8'))
        claims = json.loads(_b64url_decode(payload_b64).decode('utf-8'))
        signature = _b64url_decode(sig_b64)
    except Exception as exc:
        raise OAuthVerificationError('Invalid JWT encoding.') from exc

    alg = header.get('alg', '')
    signing_input = f'{header_b64}.{payload_b64}'.encode('ascii')

    if alg == 'HS256':
        secret = _get_supabase_jwt_secret()
        if not secret:
            raise OAuthVerificationError('Supabase JWT secret is not configured.')
        expected = hmac.new(secret.encode('utf-8'), signing_input, hashlib.sha256).digest()
        if not hmac.compare_digest(signature, expected):
            raise OAuthVerificationError('Invalid JWT signature.')
    elif alg in ('RS256', 'ES256'):
        _verify_asymmetric_jwt(signing_input, signature, header, jwks_fetcher=jwks_fetcher)
    else:
        raise OAuthVerificationError(f'Unsupported JWT algorithm: {alg}')

    exp = claims.get('exp')
    if exp is not None:
        try:
            if float(exp) < time.time():
                raise OAuthVerificationError('JWT has expired.')
        except (TypeError, ValueError) as exc:
            raise OAuthVerificationError('Invalid JWT exp claim.') from exc

    sub = claims.get('sub')
    if not sub or not isinstance(sub, str):
        raise OAuthVerificationError('JWT missing subject claim.')

    return claims


def authenticate_and_merge_oauth(
    request,
    token: str,
    *,
    id_correlation: str = '',
) -> Tuple[HubUser, int]:
    """
    Verify Supabase Auth JWT, link/create the OAuth HubUser, and idempotently
    merge any Threads owned by the caller's hub_visitor_id guest cookie.
    """
    claims = verify_supabase_jwt(token)
    sub = claims['sub']
    user_meta = claims.get('user_metadata') if isinstance(claims.get('user_metadata'), dict) else {}
    email = str(claims.get('email') or user_meta.get('email') or '')
    display_name = str(
        user_meta.get('full_name')
        or user_meta.get('name')
        or claims.get('name')
        or email.split('@')[0]
        or ''
    )
    avatar_url = str(user_meta.get('avatar_url') or user_meta.get('picture') or '')

    with transaction.atomic():
        oauth_user, created = HubUser.objects.get_or_create(
            oauth_sub=sub,
            defaults={
                'owner_type': HubUser.OWNER_OAUTH,
                'email': email,
                'display_name': display_name[:150],
                'avatar_url': avatar_url,
            },
        )
        if not created:
            update_fields = ['last_active_at']
            if oauth_user.owner_type != HubUser.OWNER_OAUTH:
                oauth_user.owner_type = HubUser.OWNER_OAUTH
                update_fields.append('owner_type')
            if email and oauth_user.email != email:
                oauth_user.email = email
                update_fields.append('email')
            if display_name and oauth_user.display_name != display_name[:150]:
                oauth_user.display_name = display_name[:150]
                update_fields.append('display_name')
            if avatar_url and oauth_user.avatar_url != avatar_url:
                oauth_user.avatar_url = avatar_url
                update_fields.append('avatar_url')
            oauth_user.save(update_fields=update_fields)

        merged_count = 0
        raw_visitor_cookie = request.COOKIES.get(VISITOR_COOKIE_NAME)
        if raw_visitor_cookie:
            visitor_id = unsign_visitor_id(raw_visitor_cookie)
            if visitor_id:
                guest_user = HubUser.objects.filter(
                    visitor_id=visitor_id,
                    owner_type=HubUser.OWNER_PUBLIC,
                ).first()
                if guest_user is not None and guest_user.id != oauth_user.id:
                    corr_id = (
                        id_correlation
                        or request.headers.get('X-Correlation-ID', '')
                        or f'cor_{uuid.uuid4().hex[:12]}'
                    )
                    merged_ids = MergeGuestThreadsCommand().execute(
                        source_owner=guest_user,
                        target_owner=oauth_user,
                        id_correlation=corr_id,
                    )
                    merged_count = len(merged_ids)

    return oauth_user, merged_count


def _refresh_guest_window_if_expired(hub_user: HubUser) -> None:
    now = timezone.now()
    if now - hub_user.turns_window_started_at >= timedelta(hours=GUEST_WINDOW_HOURS):
        hub_user.turns_used_24h = 0
        hub_user.turns_window_started_at = now
        hub_user.save(update_fields=['turns_used_24h', 'turns_window_started_at', 'last_active_at'])


def assert_can_create_thread(hub_user: HubUser) -> None:
    """Enforce Guest Sandbox active-thread limit; no-op for OAuth users."""
    if hub_user.owner_type != HubUser.OWNER_PUBLIC:
        return
    if hub_user.threads.count() >= GUEST_THREADS_LIMIT:
        raise GuestQuotaExceededError(
            f'Guest Sandbox is limited to {GUEST_THREADS_LIMIT} active threads. Sign in with Google to continue.'
        )


def assert_can_start_turn(hub_user: HubUser, *, is_new_thread: bool) -> None:
    """Enforce Guest Sandbox 24h turn limit and thread limit; no-op for OAuth users."""
    if hub_user.owner_type != HubUser.OWNER_PUBLIC:
        return
    if hub_user.turns_used_24h >= GUEST_TURNS_LIMIT:
        raise GuestQuotaExceededError(
            f'Guest Sandbox is limited to {GUEST_TURNS_LIMIT} turns per 24 hours. Sign in with Google to continue.'
        )
    if is_new_thread:
        assert_can_create_thread(hub_user)


def consume_turn_quota(hub_user: HubUser) -> None:
    """Atomically increment 24h turn usage for Guest Sandbox users; no-op for OAuth users."""
    if hub_user.owner_type != HubUser.OWNER_PUBLIC:
        return
    HubUser.objects.filter(pk=hub_user.pk).update(
        turns_used_24h=F('turns_used_24h') + 1,
    )
    hub_user.refresh_from_db(fields=['turns_used_24h'])


def resolve_or_create_visitor(request) -> Tuple[HubUser, Optional[str]]:
    """
    Resolve an authenticated OAuth HubUser (from signed session cookie or Bearer JWT)
    or an existing Guest Sandbox HubUser from `hub_visitor_id` cookie, or provision
    a new Guest Sandbox HubUser and return the signed cookie to set.
    """
    raw_oauth_cookie = request.COOKIES.get(OAUTH_SESSION_COOKIE_NAME)
    if raw_oauth_cookie:
        oauth_user_id = unsign_oauth_session(raw_oauth_cookie)
        if oauth_user_id:
            oauth_user = HubUser.objects.filter(
                id=oauth_user_id,
                owner_type=HubUser.OWNER_OAUTH,
            ).first()
            if oauth_user is not None:
                oauth_user.save(update_fields=['last_active_at'])
                return oauth_user, None

    auth_header = request.headers.get('Authorization', '')
    if auth_header.startswith('Bearer '):
        token = auth_header[7:].strip()
        if token:
            try:
                oauth_user, _ = authenticate_and_merge_oauth(request, token)
                return oauth_user, None
            except OAuthVerificationError:
                pass

    raw_cookie = request.COOKIES.get(VISITOR_COOKIE_NAME)
    if raw_cookie:
        visitor_id = unsign_visitor_id(raw_cookie)
        if visitor_id:
            hub_user = HubUser.objects.filter(visitor_id=visitor_id).first()
            if hub_user is not None:
                _refresh_guest_window_if_expired(hub_user)
                hub_user.save(update_fields=['last_active_at'])
                return hub_user, None

    new_visitor_id = f'vis_{uuid.uuid4().hex}'
    hub_user = HubUser.objects.create(
        owner_type=HubUser.OWNER_PUBLIC,
        visitor_id=new_visitor_id,
    )
    return hub_user, sign_visitor_id(new_visitor_id)


def build_auth_me_payload(hub_user: HubUser) -> dict:
    """Serialize HubUser into the AuthMeDto contract."""
    from agents.workspace_oauth import get_workspace_status

    is_public = hub_user.owner_type == HubUser.OWNER_PUBLIC
    threads_rel = getattr(hub_user, 'threads', None)
    threads_used = threads_rel.count() if threads_rel is not None else 0
    workspace_status = get_workspace_status(hub_user)

    return {
        'owner_type': hub_user.owner_type,
        'owner_id': hub_user.visitor_id if is_public and hub_user.visitor_id else str(hub_user.id),
        'display_name': hub_user.display_name or None,
        'email': hub_user.email or None,
        'avatar_url': hub_user.avatar_url or None,
        'workspace_connected': workspace_status['connected'],
        'workspace_scopes': workspace_status['scopes'],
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
        domain=getattr(settings, 'SESSION_COOKIE_DOMAIN', None),
    )


def attach_oauth_session_cookie(response, signed_cookie_value: str) -> None:
    response.set_cookie(
        key=OAUTH_SESSION_COOKIE_NAME,
        value=signed_cookie_value,
        max_age=OAUTH_COOKIE_MAX_AGE,
        httponly=True,
        samesite='Lax',
        secure=not settings.DEBUG,
        domain=getattr(settings, 'SESSION_COOKIE_DOMAIN', None),
    )


def clear_visitor_cookie(response) -> None:
    response.delete_cookie(
        VISITOR_COOKIE_NAME,
        samesite='Lax',
        domain=getattr(settings, 'SESSION_COOKIE_DOMAIN', None),
    )


def clear_oauth_session_cookie(response) -> None:
    response.delete_cookie(
        OAUTH_SESSION_COOKIE_NAME,
        samesite='Lax',
        domain=getattr(settings, 'SESSION_COOKIE_DOMAIN', None),
    )
