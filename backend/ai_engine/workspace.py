"""Pure-Python Google Workspace adapter for Email Report and Google Sheets agents."""

from __future__ import annotations

from collections.abc import Callable
import base64
from email.message import EmailMessage
import json
from typing import Any
from urllib.parse import quote
import urllib.request

WorkspaceHttpRequester = Callable[[str, str], dict[str, Any]]
WorkspaceHttpMethodRequester = Callable[[str, str, str, dict[str, Any] | None], dict[str, Any]]

GMAIL_MESSAGES_URL = 'https://gmail.googleapis.com/gmail/v1/users/me/messages?maxResults=5'
GMAIL_SEND_URL = 'https://gmail.googleapis.com/gmail/v1/users/me/messages/send'
DRIVE_SHEETS_URL = (
    'https://www.googleapis.com/drive/v3/files'
    "?q=mimeType%3D'application%2Fvnd.google-apps.spreadsheet'&pageSize=5&fields=files(id,name)"
)
SHEETS_API_BASE = 'https://sheets.googleapis.com/v4/spreadsheets'


def default_workspace_http_request(
    method: str,
    url: str,
    access_token: str,
    body: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Perform an authenticated HTTP request to Google Workspace APIs using an ephemeral token."""
    headers = {
        'Authorization': f'Bearer {access_token}',
        'Accept': 'application/json',
    }
    data_bytes: bytes | None = None
    if body is not None:
        headers['Content-Type'] = 'application/json'
        data_bytes = json.dumps(body).encode('utf-8')
    req = urllib.request.Request(
        url,
        data=data_bytes,
        headers=headers,
        method=method.upper(),
    )
    with urllib.request.urlopen(req, timeout=6.0) as resp:
        raw = resp.read().decode('utf-8').strip()
        return json.loads(raw) if raw else {}


def default_workspace_http_get(url: str, access_token: str) -> dict[str, Any]:
    """Perform an authenticated GET request to Google Workspace APIs using an ephemeral token."""
    return default_workspace_http_request('GET', url, access_token)


def _rows_from_sheet_values(values: list[list[Any]]) -> list[dict[str, Any]]:
    if not values:
        return []
    headers = [str(col).strip() or f'col_{idx}' for idx, col in enumerate(values[0])]
    rows: list[dict[str, Any]] = []
    for raw_row in values[1:]:
        row_dict: dict[str, Any] = {}
        for idx, header in enumerate(headers):
            row_dict[header] = raw_row[idx] if idx < len(raw_row) else ''
        rows.append(row_dict)
    return rows


def read_google_sheet(
    access_token: str,
    spreadsheet_id: str | None = None,
    range_name: str = 'A1:Z100',
    *,
    http_requester: WorkspaceHttpMethodRequester | None = None,
) -> dict[str, Any]:
    """Read rows from a Google Sheet via Drive discovery + Sheets v4 API."""
    requester = http_requester or default_workspace_http_request
    target_id = (spreadsheet_id or '').strip()
    sheet_name = 'Q4_AI_Hub_Tracker'

    if not target_id:
        drive_data = requester('GET', DRIVE_SHEETS_URL, access_token, None)
        files = drive_data.get('files') if isinstance(drive_data.get('files'), list) else []
        if not files or not isinstance(files[0], dict) or not files[0].get('id'):
            return {'spreadsheet_id': None, 'sheet_name': sheet_name, 'rows': []}
        target_id = str(files[0]['id'])
        sheet_name = str(files[0].get('name') or sheet_name)

    encoded_range = quote(range_name, safe='!:')
    values_url = f'{SHEETS_API_BASE}/{quote(target_id, safe="")}/values/{encoded_range}'
    sheet_data = requester('GET', values_url, access_token, None)
    raw_values = sheet_data.get('values') if isinstance(sheet_data.get('values'), list) else []
    return {
        'spreadsheet_id': target_id,
        'sheet_name': sheet_name,
        'rows': _rows_from_sheet_values(raw_values),
    }


def append_google_sheet_row(
    access_token: str,
    spreadsheet_id: str,
    row: list[Any] | dict[str, Any],
    range_name: str = 'A1',
    *,
    headers: list[str] | None = None,
    http_requester: WorkspaceHttpMethodRequester | None = None,
) -> dict[str, Any]:
    """Append a single row to a Google Sheet via Sheets v4 values:append."""
    requester = http_requester or default_workspace_http_request
    if isinstance(row, dict):
        if headers:
            row_values = [row.get(key, '') for key in headers]
        else:
            row_values = list(row.values())
    else:
        row_values = list(row)
    encoded_range = quote(range_name, safe='!:')
    append_url = (
        f'{SHEETS_API_BASE}/{quote(spreadsheet_id, safe="")}/values/{encoded_range}:append'
        '?valueInputOption=USER_ENTERED'
    )
    return requester('POST', append_url, access_token, {'values': [row_values]})


def write_google_sheet_rows(
    access_token: str,
    spreadsheet_id: str,
    rows: list[dict[str, Any]],
    range_name: str = 'A1',
    *,
    http_requester: WorkspaceHttpMethodRequester | None = None,
) -> dict[str, Any]:
    """Overwrite a Google Sheet range with header + row values via Sheets v4 PUT."""
    requester = http_requester or default_workspace_http_request
    if rows:
        headers = list(rows[0].keys())
        values: list[list[Any]] = [headers, *[[row.get(h, '') for h in headers] for row in rows]]
    else:
        values = []
    encoded_range = quote(range_name, safe='!:')
    put_url = (
        f'{SHEETS_API_BASE}/{quote(spreadsheet_id, safe="")}/values/{encoded_range}'
        '?valueInputOption=USER_ENTERED'
    )
    return requester('PUT', put_url, access_token, {'values': values})


def list_gmail_messages(
    access_token: str,
    max_results: int = 5,
    *,
    http_requester: WorkspaceHttpMethodRequester | None = None,
) -> list[dict[str, Any]]:
    """List recent Gmail message IDs using the authenticated user's ephemeral token."""
    requester = http_requester or default_workspace_http_request
    url = f'https://gmail.googleapis.com/gmail/v1/users/me/messages?maxResults={max(1, int(max_results))}'
    data = requester('GET', url, access_token, None)
    messages = data.get('messages')
    return messages if isinstance(messages, list) else []


def send_gmail_message(
    access_token: str,
    *,
    to: str,
    subject: str,
    body_text: str,
    http_requester: WorkspaceHttpMethodRequester | None = None,
) -> dict[str, Any]:
    """Send an email through Gmail API messages.send using RFC 2822 base64url payload."""
    requester = http_requester or default_workspace_http_request
    msg = EmailMessage()
    msg['To'] = to
    msg['Subject'] = subject
    msg.set_content(body_text)
    raw_encoded = base64.urlsafe_b64encode(msg.as_bytes()).decode('ascii')
    return requester('POST', GMAIL_SEND_URL, access_token, {'raw': raw_encoded})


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
