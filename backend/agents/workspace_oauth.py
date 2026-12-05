"""Encrypted Google Workspace OAuth token lifecycle, state signing, and ephemeral access resolution."""

from __future__ import annotations

import base64
from datetime import timedelta
import hashlib
import json
import os
from typing import Any, Callable
from urllib.parse import urlencode
import urllib.request
import uuid

from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings
from django.core.signing import BadSignature, SignatureExpired, TimestampSigner
from django.utils import timezone

from agents.models import HubUser, WorkspaceOAuthCredential

WORKSPACE_OAUTH_SCOPES: tuple[str, ...] = (
    'https://www.googleapis.com/auth/gmail.readonly',
    'https://www.googleapis.com/auth/gmail.send',
    'https://www.googleapis.com/auth/spreadsheets',
    'https://www.googleapis.com/auth/drive.readonly',
)

GOOGLE_AUTH_URL = 'https://accounts.google.com/o/oauth2/v2/auth'
GOOGLE_TOKEN_URL = 'https://oauth2.googleapis.com/token'
GOOGLE_REVOKE_URL = 'https://oauth2.googleapis.com/revoke'

_STATE_SALT = 'hub.workspace.oauth.state'
_STATE_MAX_AGE_SECONDS = 600
_TOKEN_REFRESH_MARGIN_SECONDS = 60

HttpFormRequester = Callable[[str, dict[str, str]], dict[str, Any]]


class WorkspaceOAuthError(Exception):
    """Raised when Workspace OAuth linking, state verification, or token exchange fails."""


def _derive_fernet_key() -> bytes:
    configured = (
        getattr(settings, 'WORKSPACE_ENCRYPTION_KEY', '')
        or os.environ.get('SECRET_WORKSPACE_ENCRYPTION_KEY', '')
        or os.environ.get('ENV_WORKSPACE_ENCRYPTION_KEY', '')
    ).strip()
    if configured:
        try:
            raw = configured.encode('utf-8')
            Fernet(raw)
            return raw
        except Exception:
            digest = hashlib.sha256(configured.encode('utf-8')).digest()
            return base64.urlsafe_b64encode(digest)

    secret_source = str(getattr(settings, 'SECRET_KEY', '') or 'local-workspace-fallback')
    digest = hashlib.sha256(f'workspace-oauth:{secret_source}'.encode('utf-8')).digest()
    return base64.urlsafe_b64encode(digest)


def encrypt_token(plaintext: str) -> str:
    """Encrypt a sensitive OAuth token at rest using application-managed Fernet symmetric encryption."""
    if not plaintext:
        return ''
    fernet = Fernet(_derive_fernet_key())
    return fernet.encrypt(plaintext.encode('utf-8')).decode('ascii')


def decrypt_token(ciphertext: str) -> str:
    """Decrypt a stored OAuth token; raises WorkspaceOAuthError if invalid or tampered."""
    if not ciphertext:
        return ''
    fernet = Fernet(_derive_fernet_key())
    try:
        return fernet.decrypt(ciphertext.encode('ascii')).decode('utf-8')
    except InvalidToken as exc:
        raise WorkspaceOAuthError('Stored Workspace OAuth token could not be decrypted.') from exc


def _default_form_post(url: str, data: dict[str, str]) -> dict[str, Any]:
    encoded = urlencode(data).encode('utf-8')
    req = urllib.request.Request(
        url,
        data=encoded,
        headers={'Content-Type': 'application/x-www-form-urlencoded'},
        method='POST',
    )
    with urllib.request.urlopen(req, timeout=5.0) as resp:
        body = resp.read().decode('utf-8').strip()
        return json.loads(body) if body else {}


def _google_client_config() -> tuple[str, str, str]:
    client_id = (
        getattr(settings, 'GOOGLE_WORKSPACE_CLIENT_ID', '')
        or os.environ.get('ENV_GOOGLE_WORKSPACE_CLIENT_ID', '')
        or os.environ.get('GOOGLE_WORKSPACE_CLIENT_ID', '')
    ).strip()
    client_secret = (
        getattr(settings, 'GOOGLE_WORKSPACE_CLIENT_SECRET', '')
        or os.environ.get('SECRET_GOOGLE_WORKSPACE_CLIENT_SECRET', '')
        or os.environ.get('ENV_GOOGLE_WORKSPACE_CLIENT_SECRET', '')
        or os.environ.get('GOOGLE_WORKSPACE_CLIENT_SECRET', '')
    ).strip()
    redirect_uri = (
        getattr(settings, 'GOOGLE_WORKSPACE_REDIRECT_URI', '')
        or os.environ.get('ENV_GOOGLE_WORKSPACE_REDIRECT_URI', '')
        or os.environ.get('GOOGLE_WORKSPACE_REDIRECT_URI', '')
    ).strip()
    return client_id, client_secret, redirect_uri


def build_workspace_connect_url(
    hub_user: HubUser,
    *,
    redirect_uri: str | None = None,
) -> dict[str, str]:
    """Generate a signed state token and Google Workspace OAuth authorization URL."""
    if hub_user.owner_type != HubUser.OWNER_OAUTH:
        raise WorkspaceOAuthError('Sign in with Google before connecting Google Workspace.')

    client_id, _, default_redirect_uri = _google_client_config()
    resolved_redirect = (redirect_uri or default_redirect_uri).strip()
    if not client_id:
        raise WorkspaceOAuthError('Google Workspace OAuth client_id is not configured.')
    if not resolved_redirect:
        raise WorkspaceOAuthError('Google Workspace OAuth redirect_uri is not configured.')

    signer = TimestampSigner(salt=_STATE_SALT)
    state_payload = f'{hub_user.id}:{uuid.uuid4().hex}'
    signed_state = signer.sign(state_payload)

    query = urlencode(
        {
            'client_id': client_id,
            'redirect_uri': resolved_redirect,
            'response_type': 'code',
            'scope': ' '.join(WORKSPACE_OAUTH_SCOPES),
            'access_type': 'offline',
            'prompt': 'consent',
            'include_granted_scopes': 'true',
            'state': signed_state,
        }
    )
    return {
        'auth_url': f'{GOOGLE_AUTH_URL}?{query}',
        'state': signed_state,
    }


def verify_workspace_state(hub_user: HubUser, signed_state: str) -> None:
    """Verify signed OAuth state belongs to the active OAuth HubUser and is not expired."""
    if not signed_state:
        raise WorkspaceOAuthError('Missing OAuth state parameter.')
    signer = TimestampSigner(salt=_STATE_SALT)
    try:
        raw = signer.unsign(signed_state, max_age=_STATE_MAX_AGE_SECONDS)
    except SignatureExpired as exc:
        raise WorkspaceOAuthError('Workspace OAuth state has expired. Please try again.') from exc
    except BadSignature as exc:
        raise WorkspaceOAuthError('Invalid Workspace OAuth state.') from exc

    owner_id, _, _nonce = raw.partition(':')
    if owner_id != str(hub_user.id):
        raise WorkspaceOAuthError('Workspace OAuth state does not match the signed-in user.')


def store_workspace_tokens(
    hub_user: HubUser,
    *,
    refresh_token: str,
    access_token: str = '',
    expires_in: int | None = None,
    scopes: list[str] | tuple[str, ...] = (),
    connected_email: str = '',
) -> WorkspaceOAuthCredential:
    """Persist encrypted Workspace OAuth refresh/access tokens for an OAuth HubUser."""
    if hub_user.owner_type != HubUser.OWNER_OAUTH:
        raise WorkspaceOAuthError('Cannot store Workspace credentials for a Guest Sandbox visitor.')

    expires_at = (
        timezone.now() + timedelta(seconds=max(60, int(expires_in)))
        if expires_in is not None
        else None
    )
    existing = WorkspaceOAuthCredential.objects.filter(owner=hub_user).first()
    encrypted_refresh = (
        encrypt_token(refresh_token)
        if refresh_token
        else (existing.encrypted_refresh_token if existing else '')
    )
    if not encrypted_refresh:
        raise WorkspaceOAuthError('Google did not return a Workspace refresh token.')

    defaults = {
        'encrypted_refresh_token': encrypted_refresh,
        'encrypted_access_token': encrypt_token(access_token) if access_token else '',
        'granted_scopes': list(scopes),
        'token_expires_at': expires_at,
        'connected_email': connected_email or hub_user.email or '',
    }
    cred, _ = WorkspaceOAuthCredential.objects.update_or_create(
        owner=hub_user,
        defaults=defaults,
    )
    return cred


def exchange_workspace_code(
    hub_user: HubUser,
    *,
    code: str,
    state: str,
    redirect_uri: str | None = None,
    token_requester: HttpFormRequester | None = None,
) -> WorkspaceOAuthCredential:
    """Verify OAuth state, exchange authorization code with Google, and store encrypted tokens."""
    if hub_user.owner_type != HubUser.OWNER_OAUTH:
        raise WorkspaceOAuthError('Sign in with Google before connecting Google Workspace.')
    verify_workspace_state(hub_user, state)
    if not code or not code.strip():
        raise WorkspaceOAuthError('Missing authorization code.')

    client_id, client_secret, default_redirect_uri = _google_client_config()
    resolved_redirect = (redirect_uri or default_redirect_uri).strip()
    if not client_id or not client_secret or not resolved_redirect:
        raise WorkspaceOAuthError('Google Workspace OAuth client credentials are not configured.')

    requester = token_requester or _default_form_post
    try:
        token_data = requester(
            GOOGLE_TOKEN_URL,
            {
                'code': code.strip(),
                'client_id': client_id,
                'client_secret': client_secret,
                'redirect_uri': resolved_redirect,
                'grant_type': 'authorization_code',
            },
        )
    except Exception as exc:
        raise WorkspaceOAuthError('Failed to exchange Google Workspace authorization code.') from exc

    access_token = str(token_data.get('access_token') or '')
    refresh_token = str(token_data.get('refresh_token') or '')
    expires_in = token_data.get('expires_in')
    raw_scope = str(token_data.get('scope') or '')
    scopes = [s for s in raw_scope.split(' ') if s] if raw_scope else list(WORKSPACE_OAUTH_SCOPES)

    return store_workspace_tokens(
        hub_user,
        refresh_token=refresh_token,
        access_token=access_token,
        expires_in=int(expires_in) if expires_in is not None else 3600,
        scopes=scopes,
    )


def resolve_workspace_access_token(
    hub_user: HubUser,
    *,
    token_requester: HttpFormRequester | None = None,
) -> str | None:
    """
    Decrypt a short-lived Google Workspace access token for RunContext injection.

    Returns None for Guest Sandbox visitors or OAuth users without a connected Workspace.
    """
    if hub_user.owner_type != HubUser.OWNER_OAUTH:
        return None

    cred = WorkspaceOAuthCredential.objects.filter(owner=hub_user).first()
    if cred is None or not cred.encrypted_refresh_token:
        return None

    now = timezone.now()
    if (
        cred.encrypted_access_token
        and cred.token_expires_at is not None
        and cred.token_expires_at > now + timedelta(seconds=_TOKEN_REFRESH_MARGIN_SECONDS)
    ):
        try:
            return decrypt_token(cred.encrypted_access_token)
        except WorkspaceOAuthError:
            return None

    try:
        refresh_token = decrypt_token(cred.encrypted_refresh_token)
    except WorkspaceOAuthError:
        return None

    client_id, client_secret, _ = _google_client_config()
    payload: dict[str, str] = {
        'refresh_token': refresh_token,
        'grant_type': 'refresh_token',
    }
    if client_id:
        payload['client_id'] = client_id
    if client_secret:
        payload['client_secret'] = client_secret

    requester = token_requester or _default_form_post
    try:
        refreshed = requester(GOOGLE_TOKEN_URL, payload)
    except Exception:
        return None

    new_access_token = str(refreshed.get('access_token') or '')
    if not new_access_token:
        return None

    expires_in = int(refreshed.get('expires_in') or 3600)
    cred.encrypted_access_token = encrypt_token(new_access_token)
    cred.token_expires_at = now + timedelta(seconds=max(60, expires_in))
    cred.save(update_fields=['encrypted_access_token', 'token_expires_at', 'updated_at'])
    return new_access_token


def revoke_workspace_tokens(
    hub_user: HubUser,
    *,
    revoke_requester: HttpFormRequester | None = None,
) -> None:
    """Best-effort revoke Google Workspace refresh token and delete encrypted DB record."""
    cred = WorkspaceOAuthCredential.objects.filter(owner=hub_user).first()
    if cred is None:
        return

    requester = revoke_requester or _default_form_post
    if cred.encrypted_refresh_token:
        try:
            refresh_token = decrypt_token(cred.encrypted_refresh_token)
            if refresh_token:
                requester(GOOGLE_REVOKE_URL, {'token': refresh_token})
        except Exception:
            pass

    cred.delete()


def get_workspace_status(hub_user: HubUser) -> dict[str, Any]:
    """Return safe, secret-free Google Workspace connection status for a HubUser."""
    is_oauth = hub_user.owner_type == HubUser.OWNER_OAUTH
    cred = WorkspaceOAuthCredential.objects.filter(owner=hub_user).first() if is_oauth else None
    connected = bool(cred and cred.encrypted_refresh_token)
    return {
        'connected': connected,
        'mode': 'oauth' if connected else 'sandbox',
        'can_connect': is_oauth,
        'scopes': list(cred.granted_scopes) if connected and cred else [],
        'expires_at': (
            cred.token_expires_at.isoformat()
            if connected and cred and cred.token_expires_at
            else None
        ),
        'connected_email': (cred.connected_email or None) if connected and cred else None,
    }
