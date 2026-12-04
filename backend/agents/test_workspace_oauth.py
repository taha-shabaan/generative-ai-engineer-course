from datetime import timedelta
import json
from unittest.mock import patch

from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APITestCase

from agents.models import HubUser, WorkspaceOAuthCredential
from agents.workspace_oauth import (
    decrypt_token,
    encrypt_token,
    get_workspace_status,
    resolve_workspace_access_token,
    revoke_workspace_tokens,
    store_workspace_tokens,
)


class WorkspaceOAuthEncryptionTests(TestCase):
    def test_encrypt_and_decrypt_token_roundtrip_and_at_rest_isolation(self):
        plaintext = '1//0g-refresh-token-secret-value'
        ciphertext = encrypt_token(plaintext)

        self.assertNotEqual(ciphertext, plaintext)
        self.assertNotIn(plaintext, ciphertext)
        self.assertEqual(decrypt_token(ciphertext), plaintext)

    def test_store_resolve_refresh_and_revoke_workspace_tokens(self):
        guest = HubUser.objects.create(owner_type=HubUser.OWNER_PUBLIC, visitor_id='vis_guest_1')
        self.assertIsNone(resolve_workspace_access_token(guest))
        self.assertFalse(get_workspace_status(guest)['connected'])

        oauth_user = HubUser.objects.create(
            owner_type=HubUser.OWNER_OAUTH,
            oauth_sub='sub-workspace-1',
            email='alice@example.com',
        )
        self.assertIsNone(resolve_workspace_access_token(oauth_user))

        store_workspace_tokens(
            oauth_user,
            refresh_token='1//refresh-xyz',
            access_token='ya29.valid-access',
            expires_in=3600,
            scopes=['https://www.googleapis.com/auth/gmail.readonly'],
            connected_email='alice@example.com',
        )

        cred = WorkspaceOAuthCredential.objects.get(owner=oauth_user)
        self.assertNotEqual(cred.encrypted_refresh_token, '1//refresh-xyz')
        self.assertNotIn('1//refresh-xyz', cred.encrypted_refresh_token)
        self.assertNotEqual(cred.encrypted_access_token, 'ya29.valid-access')
        self.assertEqual(resolve_workspace_access_token(oauth_user), 'ya29.valid-access')

        # Force expiry to trigger refresh via mocked HTTP edge
        cred.token_expires_at = timezone.now() - timedelta(minutes=5)
        cred.save(update_fields=['token_expires_at'])

        def fake_http_post(url: str, data: dict) -> dict:
            self.assertEqual(url, 'https://oauth2.googleapis.com/token')
            self.assertEqual(data['refresh_token'], '1//refresh-xyz')
            self.assertEqual(data['grant_type'], 'refresh_token')
            return {
                'access_token': 'ya29.refreshed-access',
                'expires_in': 3600,
                'scope': 'https://www.googleapis.com/auth/gmail.readonly',
            }

        refreshed = resolve_workspace_access_token(oauth_user, token_requester=fake_http_post)
        self.assertEqual(refreshed, 'ya29.refreshed-access')

        status = get_workspace_status(oauth_user)
        self.assertTrue(status['connected'])
        self.assertEqual(status['mode'], 'oauth')
        self.assertIn('https://www.googleapis.com/auth/gmail.readonly', status['scopes'])

        revoked_urls: list[str] = []

        def fake_revoke(url: str, data: dict) -> dict:
            revoked_urls.append(url)
            self.assertEqual(data['token'], '1//refresh-xyz')
            return {}

        revoke_workspace_tokens(oauth_user, revoke_requester=fake_revoke)
        self.assertEqual(revoked_urls, ['https://oauth2.googleapis.com/revoke'])
        self.assertFalse(WorkspaceOAuthCredential.objects.filter(owner=oauth_user).exists())
        self.assertIsNone(resolve_workspace_access_token(oauth_user))



class WorkspaceOAuthApiTests(APITestCase):
    def _create_oauth_session(self, sub: str = 'sub-api-1', email: str = 'bob@example.com') -> HubUser:
        from agents.identity import OAUTH_SESSION_COOKIE_NAME, sign_oauth_session

        user = HubUser.objects.create(
            owner_type=HubUser.OWNER_OAUTH,
            oauth_sub=sub,
            email=email,
            display_name='Bob',
        )
        self.client.cookies[OAUTH_SESSION_COOKIE_NAME] = sign_oauth_session(str(user.id))
        return user

    def test_guest_cannot_connect_and_gets_sandbox_status(self):
        status_resp = self.client.get('/api/workspace/oauth/status')
        self.assertEqual(status_resp.status_code, 200)
        self.assertEqual(
            status_resp.json(),
            {
                'connected': False,
                'mode': 'sandbox',
                'can_connect': False,
                'scopes': [],
                'expires_at': None,
                'connected_email': None,
            },
        )

        connect_resp = self.client.post('/api/workspace/oauth/connect', {}, format='json')
        self.assertEqual(connect_resp.status_code, 401)

        disconnect_resp = self.client.post('/api/workspace/oauth/disconnect', {}, format='json')
        self.assertEqual(disconnect_resp.status_code, 401)

    @override_settings(
        GOOGLE_WORKSPACE_CLIENT_ID='test-client-id.apps.googleusercontent.com',
        GOOGLE_WORKSPACE_CLIENT_SECRET='test-client-secret',
        GOOGLE_WORKSPACE_REDIRECT_URI='http://localhost:5173/',
    )
    def test_oauth_user_connect_callback_status_and_disconnect_lifecycle(self):
        oauth_user = self._create_oauth_session()

        connect_resp = self.client.post('/api/workspace/oauth/connect', {}, format='json')
        self.assertEqual(connect_resp.status_code, 200)
        connect_data = connect_resp.json()
        self.assertIn('https://accounts.google.com/o/oauth2/v2/auth', connect_data['auth_url'])
        self.assertIn('gmail.readonly', connect_data['auth_url'])
        self.assertIn('spreadsheets', connect_data['auth_url'])
        state = connect_data['state']

        def fake_token_post(url: str, data: dict) -> dict:
            self.assertEqual(url, 'https://oauth2.googleapis.com/token')
            self.assertEqual(data['code'], 'auth-code-123')
            return {
                'access_token': 'ya29.secret-access-token',
                'refresh_token': '1//secret-refresh-token',
                'expires_in': 3600,
                'scope': 'https://www.googleapis.com/auth/gmail.readonly https://www.googleapis.com/auth/spreadsheets',
            }

        with patch('agents.workspace_oauth._default_form_post', side_effect=fake_token_post):
            cb_resp = self.client.post(
                '/api/workspace/oauth/callback',
                {'code': 'auth-code-123', 'state': state},
                format='json',
            )
        self.assertEqual(cb_resp.status_code, 200)
        cb_data = cb_resp.json()
        self.assertTrue(cb_data['connected'])
        self.assertEqual(cb_data['mode'], 'oauth')
        self.assertNotIn('ya29.secret-access-token', json.dumps(cb_data))
        self.assertNotIn('1//secret-refresh-token', json.dumps(cb_data))

        me_resp = self.client.get('/api/auth/me')
        self.assertEqual(me_resp.status_code, 200)
        self.assertTrue(me_resp.json()['workspace_connected'])
        self.assertIn('https://www.googleapis.com/auth/spreadsheets', me_resp.json()['workspace_scopes'])

        with patch('agents.workspace_oauth._default_form_post', return_value={}) as mock_revoke:
            disc_resp = self.client.post('/api/workspace/oauth/disconnect', {}, format='json')
        self.assertEqual(disc_resp.status_code, 200)
        self.assertFalse(disc_resp.json()['connected'])
        self.assertEqual(disc_resp.json()['mode'], 'sandbox')
        self.assertEqual(mock_revoke.call_count, 1)
        self.assertFalse(WorkspaceOAuthCredential.objects.filter(owner=oauth_user).exists())



class WorkspaceTokenInjectionAndFallbackTests(APITestCase):
    def test_chat_injects_ephemeral_token_only_when_workspace_connected(self):
        from agents.identity import OAUTH_SESSION_COOKIE_NAME, sign_oauth_session
        from agents.workspace_oauth import store_workspace_tokens

        # 1. Guest visitor -> workspace_access_token is None
        captured_contexts: list[object] = []

        def fake_stream_chat(**kwargs):
            captured_contexts.append(kwargs.get('run_context'))
            yield {'type': 'token.delta', 'delta': 'Sandbox reply'}

        with patch('agents.views.stream_chat_completion', side_effect=fake_stream_chat):
            guest_resp = self.client.post(
                '/api/chat',
                data=json.dumps(
                    {
                        'agent_id': 'email',
                        'model_id': 'gemini-2.5-flash',
                        'message': 'Draft weekly report',
                        'toggles': {'web_search': False, 'rag': False, 'voice_auto_speak': False},
                    }
                ),
                content_type='application/json',
            )
            self.assertEqual(guest_resp.status_code, 200)
            b''.join(guest_resp.streaming_content)

        self.assertEqual(len(captured_contexts), 1)
        self.assertIsNone(captured_contexts[0].workspace_access_token)
        self.assertTrue(captured_contexts[0].is_guest_sandbox)

        # 2. Signed-in OAuth user WITHOUT Workspace connected -> token is None
        oauth_user = HubUser.objects.create(
            owner_type=HubUser.OWNER_OAUTH,
            oauth_sub='sub-inject-1',
            email='carol@example.com',
        )
        self.client.cookies[OAUTH_SESSION_COOKIE_NAME] = sign_oauth_session(str(oauth_user.id))

        sheets_disconnected = self.client.get('/api/sheets')
        self.assertEqual(sheets_disconnected.status_code, 200)
        self.assertEqual(sheets_disconnected.json()['mode'], 'sandbox')

        with patch('agents.views.stream_chat_completion', side_effect=fake_stream_chat):
            no_ws_resp = self.client.post(
                '/api/chat',
                data=json.dumps(
                    {
                        'agent_id': 'sheets',
                        'model_id': 'gemini-2.5-flash',
                        'message': 'Check my tracker',
                        'toggles': {'web_search': False, 'rag': False, 'voice_auto_speak': False},
                    }
                ),
                content_type='application/json',
            )
            self.assertEqual(no_ws_resp.status_code, 200)
            b''.join(no_ws_resp.streaming_content)

        self.assertEqual(len(captured_contexts), 2)
        self.assertIsNone(captured_contexts[1].workspace_access_token)

        # 3. Signed-in OAuth user WITH Workspace connected -> ephemeral token injected
        store_workspace_tokens(
            oauth_user,
            refresh_token='1//refresh-carol',
            access_token='ya29.ephemeral-carol',
            expires_in=3600,
            scopes=['https://www.googleapis.com/auth/spreadsheets'],
        )

        sheets_connected = self.client.get('/api/sheets')
        self.assertEqual(sheets_connected.status_code, 200)
        self.assertEqual(sheets_connected.json()['mode'], 'oauth')

        with patch('agents.views.stream_chat_completion', side_effect=fake_stream_chat):
            ws_resp = self.client.post(
                '/api/chat',
                data=json.dumps(
                    {
                        'agent_id': 'sheets',
                        'model_id': 'gemini-2.5-flash',
                        'message': 'Summarize my sheet',
                        'toggles': {'web_search': False, 'rag': False, 'voice_auto_speak': False},
                    }
                ),
                content_type='application/json',
            )
            self.assertEqual(ws_resp.status_code, 200)
            b''.join(ws_resp.streaming_content)

        self.assertEqual(len(captured_contexts), 3)
        ctx = captured_contexts[2]
        self.assertEqual(ctx.workspace_access_token, 'ya29.ephemeral-carol')
        self.assertNotIn('ya29.ephemeral-carol', repr(ctx))
        self.assertNotIn('ya29.ephemeral-carol', json.dumps(ctx.to_trace_metadata()))
        self.assertNotIn('ya29.ephemeral-carol', json.dumps(ctx.to_checkpoint_config()))

    def test_ai_engine_email_and_sheets_use_workspace_token_or_fallback_to_sandbox(self):
        from langgraph.checkpoint.memory import InMemorySaver

        from ai_engine.checkpoint import create_strict_serde
        from ai_engine.context import RunContext
        from ai_engine.registry import AgentRegistry

        captured_prompts: list[str] = []

        class StubLlm:
            def stream(self, messages):
                captured_prompts.append(str(messages[0].content))
                yield type('Chunk', (), {'content': 'OK'})()

        saver = InMemorySaver(serde=create_strict_serde())
        registry = AgentRegistry(checkpointer=saver)

        called_urls: list[tuple[str, str]] = []

        def fake_workspace_http(url: str, access_token: str) -> dict:
            called_urls.append((url, access_token))
            if 'gmail.googleapis.com' in url:
                return {'messages': [{'id': 'msg_1'}, {'id': 'msg_2'}]}
            return {'files': [{'id': 'sheet_1', 'name': 'Q4_Real_Budget'}]}

        # Connected Email turn -> calls Gmail API with ephemeral token
        email_ctx = RunContext(
            run_id='run_ws_email',
            id_correlation='cor_ws_email',
            thread_id='thr_ws_email',
            agent_id='email',
            model_profile={'id': 'gemini-2.5-flash'},
            visitor_id='user_1',
            is_authenticated=True,
            is_guest_sandbox=False,
            workspace_access_token='ya29.live-email-token',
        )
        list(
            registry.stream_turn(
                run_context=email_ctx,
                message='Send executive report',
                history=[],
                model_factory=lambda _profile: StubLlm(),
                workspace_http_requester=fake_workspace_http,
            )
        )
        self.assertEqual(len(called_urls), 1)
        self.assertIn('gmail.googleapis.com', called_urls[0][0])
        self.assertEqual(called_urls[0][1], 'ya29.live-email-token')
        self.assertIn('Google Workspace (Connected)', captured_prompts[0])

        # Verify checkpoint does NOT contain the token
        saved = saver.get_tuple(email_ctx.to_checkpoint_config())
        self.assertIsNotNone(saved)
        self.assertNotIn('ya29.live-email-token', repr(saved))

        # Guest Sandbox Sheets turn -> does NOT call Google APIs, uses Sandbox fallback
        sandbox_ctx = RunContext(
            run_id='run_sb_sheets',
            id_correlation='cor_sb_sheets',
            thread_id='thr_sb_sheets',
            agent_id='sheets',
            model_profile={'id': 'gemini-2.5-flash'},
            visitor_id='vis_guest',
            is_authenticated=False,
            is_guest_sandbox=True,
            workspace_access_token=None,
        )
        list(
            registry.stream_turn(
                run_context=sandbox_ctx,
                message='Read demo sheet',
                history=[],
                model_factory=lambda _profile: StubLlm(),
                workspace_http_requester=fake_workspace_http,
            )
        )
        self.assertEqual(len(called_urls), 1)  # No new HTTP call
        self.assertIn('Guest Sandbox', captured_prompts[1])
