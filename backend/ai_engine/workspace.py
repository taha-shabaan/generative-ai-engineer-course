"""Pure-Python Google Workspace adapter for Email Report and Google Sheets agents."""

from __future__ import annotations

from collections.abc import Callable
import json
from typing import Any
import urllib.request

WorkspaceHttpRequester = Callable[[str, str], dict[str, Any]]

GMAIL_MESSAGES_URL = 'https://gmail.googleapis.com/gmail/v1/users/me/messages?maxResults=5'
DRIVE_SHEETS_URL = (
    'https://www.googleapis.com/drive/v3/files'
    "?q=mimeType%3D'application%2Fvnd.google-apps.spreadsheet'&pageSize=5&fields=files(id,name)"
)


def default_workspace_http_get(url: str, access_token: str) -> dict[str, Any]:
    """Perform an authenticated GET request to Google Workspace APIs using an ephemeral token."""
    req = urllib.request.Request(
        url,
        headers={
            'Authorization': f'Bearer {access_token}',
            'Accept': 'application/json',
        },
        method='GET',
    )
    with urllib.request.urlopen(req, timeout=4.0) as resp:
        raw = resp.read().decode('utf-8').strip()
        return json.loads(raw) if raw else {}


def build_workspace_enrichment(
    *,
    agent_id: str,
    access_token: str | None,
    is_guest_sandbox: bool,
    http_requester: WorkspaceHttpRequester | None = None,
) -> dict[str, Any]:
    """
    Resolve Workspace context for `email` and `sheets` agents.

    Uses the ephemeral `access_token` when connected; falls back cleanly to Guest Sandbox
    when unauthenticated or disconnected.
    """
    if agent_id not in ('email', 'sheets'):
        return {'context_blocks': [], 'artifacts': []}

    if is_guest_sandbox or not access_token:
        if agent_id == 'email':
            return {
                'context_blocks': [
                    'Workspace Mode: Guest Sandbox (simulated email delivery; '
                    'no real Gmail inbox accessed or external emails sent).'
                ],
                'artifacts': [],
            }
        return {
            'context_blocks': [
                'Workspace Mode: Guest Sandbox (demo Q4_AI_Hub_Tracker sandbox sheet; '
                'connect Google Workspace to access live Google Sheets).'
            ],
            'artifacts': [],
        }

    requester = http_requester or default_workspace_http_get

    if agent_id == 'email':
        try:
            data = requester(GMAIL_MESSAGES_URL, access_token)
            messages = data.get('messages') if isinstance(data.get('messages'), list) else []
            return {
                'context_blocks': [
                    f'Workspace Mode: Google Workspace (Connected). '
                    f'Recent Gmail message count available: {len(messages)}.'
                ],
                'artifacts': [],
            }
        except Exception:
            return {
                'context_blocks': [
                    'Workspace Mode: Google Workspace (Connected, live Gmail fetch unavailable; '
                    'proceeding with draft report).'
                ],
                'artifacts': [],
            }

    # agent_id == 'sheets'
    try:
        data = requester(DRIVE_SHEETS_URL, access_token)
        files = data.get('files') if isinstance(data.get('files'), list) else []
        names = [str(f.get('name', 'Untitled')) for f in files[:5] if isinstance(f, dict)]
        summary = ', '.join(names) if names else 'No spreadsheets found'
        return {
            'context_blocks': [
                f'Workspace Mode: Google Workspace (Connected). '
                f'Accessible Google Sheets: {summary}.'
            ],
            'artifacts': [],
        }
    except Exception:
        return {
            'context_blocks': [
                'Workspace Mode: Google Workspace (Connected, live Drive fetch unavailable; '
                'using local workspace sheet view).'
            ],
            'artifacts': [],
        }
