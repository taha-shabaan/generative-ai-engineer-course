from django.test import SimpleTestCase, override_settings
from rest_framework.test import APITestCase

from agents.checks import check_no_sqlite_database
from agents.identity import VISITOR_COOKIE_NAME
from agents.models import HubUser, Thread, Turn


class AuthMeEndpointTests(APITestCase):
    def test_first_visit_issues_signed_httponly_cookie_and_guest_quota(self):
        response = self.client.get('/api/auth/me', HTTP_X_CORRELATION_ID='cor_test_1')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['X-Correlation-ID'], 'cor_test_1')

        data = response.json()
        self.assertEqual(data['owner_type'], 'public')
        self.assertTrue(data['owner_id'].startswith('vis_'))
        self.assertEqual(
            data['quota'],
            {
                'turns_used': 0,
                'turns_limit': 15,
                'threads_used': 0,
                'threads_limit': 5,
                'window_hours': 24,
            },
        )

        cookie = response.cookies.get(VISITOR_COOKIE_NAME)
        self.assertIsNotNone(cookie)
        self.assertTrue(cookie['httponly'])
        self.assertEqual(cookie['samesite'], 'Lax')
        self.assertEqual(HubUser.objects.count(), 1)

    def test_subsequent_visit_with_cookie_reuses_same_visitor(self):
        first = self.client.get('/api/auth/me')
        first_owner_id = first.json()['owner_id']

        second = self.client.get('/api/auth/me')
        self.assertEqual(second.status_code, 200)
        self.assertEqual(second.json()['owner_id'], first_owner_id)
        self.assertNotIn(VISITOR_COOKIE_NAME, second.cookies)
        self.assertEqual(HubUser.objects.count(), 1)

    def test_tampered_cookie_rotates_to_fresh_visitor(self):
        self.client.cookies[VISITOR_COOKIE_NAME] = 'vis_fake:badsignature'
        response = self.client.get('/api/auth/me')
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()['owner_id'].startswith('vis_'))
        self.assertIsNotNone(response.cookies.get(VISITOR_COOKIE_NAME))
        self.assertEqual(HubUser.objects.count(), 1)


class NoSqliteSystemCheckTests(SimpleTestCase):
    @override_settings(
        DATABASES={'default': {'ENGINE': 'django.db.backends.sqlite3', 'NAME': 'db.sqlite3'}}
    )
    def test_rejects_sqlite_engine(self):
        errors = check_no_sqlite_database(None)
        self.assertEqual(len(errors), 1)
        self.assertEqual(errors[0].id, 'agents.E001')


class ThreadEndpointsTests(APITestCase):
    def test_create_and_list_threads_scoped_to_visitor_and_updates_auth_me_quota(self):
        create_resp = self.client.post(
            '/api/threads',
            {'agent_id': 'weather', 'title': 'Cairo forecast'},
            format='json',
            HTTP_X_CORRELATION_ID='cor_thread_1',
        )
        self.assertEqual(create_resp.status_code, 201)
        self.assertEqual(create_resp['X-Correlation-ID'], 'cor_thread_1')
        created = create_resp.json()
        self.assertEqual(created['agent_id'], 'weather')
        self.assertEqual(created['title'], 'Cairo forecast')
        self.assertEqual(created['owner_type'], 'public')
        self.assertFalse(created['is_pinned'])
        self.assertEqual(created['turns'], [])

        me_resp = self.client.get('/api/auth/me')
        self.assertEqual(me_resp.status_code, 200)
        self.assertEqual(me_resp.json()['quota']['threads_used'], 1)

        # Another visitor should not see the first visitor's thread
        other_client = self.client_class()
        other_list = other_client.get('/api/threads')
        self.assertEqual(other_list.status_code, 200)
        self.assertEqual(other_list.json()['threads'], [])

        list_resp = self.client.get('/api/threads')
        self.assertEqual(list_resp.status_code, 200)
        self.assertEqual(len(list_resp.json()['threads']), 1)
        self.assertEqual(list_resp.json()['threads'][0]['id'], created['id'])

    def test_search_threads_ilike_across_title_and_turn_content(self):
        me = self.client.get('/api/auth/me')
        visitor = HubUser.objects.get(visitor_id=me.json()['owner_id'])

        t1 = Thread.objects.create(owner=visitor, agent_id='coding', title='Django ORM setup')
        Turn.objects.create(thread=t1, role='user', content='How do I configure Postgres?')
        t2 = Thread.objects.create(owner=visitor, agent_id='weather', title='Alexandria Trip')
        Turn.objects.create(thread=t2, role='assistant', content='Sunny 26C with light breeze.')

        by_title = self.client.get('/api/threads?q=django')
        self.assertEqual(by_title.status_code, 200)
        self.assertEqual([t['id'] for t in by_title.json()['threads']], [str(t1.thread_id)])

        by_turn = self.client.get('/api/threads?q=breeze')
        self.assertEqual(by_turn.status_code, 200)
        self.assertEqual([t['id'] for t in by_turn.json()['threads']], [str(t2.thread_id)])

    def test_get_patch_pin_rename_and_immutable_agent_binding(self):
        create_resp = self.client.post(
            '/api/threads',
            {'agent_id': 'sheets', 'title': 'Q1 Budget'},
            format='json',
        )
        thread_id = create_resp.json()['id']

        detail_resp = self.client.get(f'/api/threads/{thread_id}')
        self.assertEqual(detail_resp.status_code, 200)
        self.assertEqual(detail_resp.json()['agent_id'], 'sheets')

        patch_resp = self.client.patch(
            f'/api/threads/{thread_id}',
            {'title': '2026 Budget Plan', 'is_pinned': True},
            format='json',
        )
        self.assertEqual(patch_resp.status_code, 200)
        patched = patch_resp.json()
        self.assertEqual(patched['title'], '2026 Budget Plan')
        self.assertTrue(patched['is_title_custom'])
        self.assertTrue(patched['is_pinned'])

        # Attempting to mutate agent_id must be rejected
        bad_patch = self.client.patch(
            f'/api/threads/{thread_id}',
            {'agent_id': 'coding'},
            format='json',
        )
        self.assertEqual(bad_patch.status_code, 400)
        self.assertEqual(bad_patch.json()['code'], 'IMMUTABLE_AGENT_BINDING')

    def test_delete_thread_cascades_turns_and_purges_langgraph_checkpoints(self):
        from django.db import connection

        me = self.client.get('/api/auth/me')
        visitor = HubUser.objects.get(visitor_id=me.json()['owner_id'])
        thread = Thread.objects.create(owner=visitor, agent_id='general', title='To purge')
        Turn.objects.create(thread=thread, role='user', content='Hello')
        tid = str(thread.thread_id)

        # Ensure LangGraph checkpoint tables exist in test DB and contain rows for this thread_id
        with connection.cursor() as cursor:
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS checkpoints (
                    thread_id TEXT NOT NULL,
                    checkpoint_id TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS checkpoint_blobs (
                    thread_id TEXT NOT NULL,
                    channel TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS checkpoint_writes (
                    thread_id TEXT NOT NULL,
                    task_id TEXT NOT NULL
                );
                INSERT INTO checkpoints (thread_id, checkpoint_id) VALUES (%s, 'cp_1');
                INSERT INTO checkpoint_blobs (thread_id, channel) VALUES (%s, 'messages');
                INSERT INTO checkpoint_writes (thread_id, task_id) VALUES (%s, 'task_1');
                """,
                [tid, tid, tid],
            )

        del_resp = self.client.delete(f'/api/threads/{tid}')
        self.assertEqual(del_resp.status_code, 204)
        self.assertFalse(Thread.objects.filter(thread_id=tid).exists())
        self.assertFalse(Turn.objects.filter(thread_id=tid).exists())

        with connection.cursor() as cursor:
            cursor.execute('SELECT COUNT(*) FROM checkpoints WHERE thread_id = %s', [tid])
            self.assertEqual(cursor.fetchone()[0], 0)
            cursor.execute('SELECT COUNT(*) FROM checkpoint_blobs WHERE thread_id = %s', [tid])
            self.assertEqual(cursor.fetchone()[0], 0)
            cursor.execute('SELECT COUNT(*) FROM checkpoint_writes WHERE thread_id = %s', [tid])
            self.assertEqual(cursor.fetchone()[0], 0)

    def test_guest_sandbox_enforces_five_thread_limit(self):
        for i in range(5):
            resp = self.client.post('/api/threads', {'agent_id': 'general', 'title': f'T{i}'}, format='json')
            self.assertEqual(resp.status_code, 201)

        over = self.client.post('/api/threads', {'agent_id': 'general', 'title': 'T6'}, format='json')
        self.assertEqual(over.status_code, 429)
        self.assertEqual(over.json()['code'], 'RATE_LIMITED')


class GoogleOAuthAndGuestMergeTests(APITestCase):
    @staticmethod
    def _make_hs256_jwt(payload: dict, secret: str) -> str:
        import base64
        import hashlib
        import hmac
        import json

        def _b64url(data: bytes) -> str:
            return base64.urlsafe_b64encode(data).rstrip(b'=').decode('ascii')

        header_b64 = _b64url(json.dumps({'alg': 'HS256', 'typ': 'JWT'}).encode('utf-8'))
        payload_b64 = _b64url(json.dumps(payload).encode('utf-8'))
        signing_input = f'{header_b64}.{payload_b64}'.encode('ascii')
        sig = hmac.new(secret.encode('utf-8'), signing_input, hashlib.sha256).digest()
        return f'{header_b64}.{payload_b64}.{_b64url(sig)}'

    def test_google_oauth_sign_in_merges_guest_threads_idempotently(self):
        import time

        # Guest creates 2 threads
        t1 = self.client.post('/api/threads', {'agent_id': 'weather', 'title': 'Guest Weather'}, format='json')
        t2 = self.client.post('/api/threads', {'agent_id': 'coding', 'title': 'Guest Code'}, format='json')
        self.assertEqual(t1.status_code, 201)
        self.assertEqual(t2.status_code, 201)
        guest_cookie = self.client.cookies.get(VISITOR_COOKIE_NAME).value

        jwt_secret = 'test-supabase-jwt-secret-32-bytes-minimum'
        token = self._make_hs256_jwt(
            {
                'sub': 'google-oauth-sub-123',
                'email': 'taha@example.com',
                'user_metadata': {
                    'full_name': 'Taha Shabaan',
                    'avatar_url': 'https://example.com/avatar.png',
                },
                'exp': int(time.time()) + 3600,
            },
            jwt_secret,
        )

        with override_settings(SUPABASE_JWT_SECRET=jwt_secret):
            oauth_resp = self.client.post(
                '/api/auth/oauth',
                {'access_token': token},
                format='json',
                HTTP_X_CORRELATION_ID='cor_oauth_1',
            )

        self.assertEqual(oauth_resp.status_code, 200)
        self.assertEqual(oauth_resp['X-Correlation-ID'], 'cor_oauth_1')
        data = oauth_resp.json()
        self.assertEqual(data['owner_type'], 'oauth')
        self.assertEqual(data['email'], 'taha@example.com')
        self.assertEqual(data['display_name'], 'Taha Shabaan')
        self.assertEqual(data['avatar_url'], 'https://example.com/avatar.png')
        self.assertIsNone(data['quota'])

        # Guest cookie cleared, OAuth session cookie set
        self.assertEqual(oauth_resp.cookies[VISITOR_COOKIE_NAME].value, '')
        self.assertIn('hub_oauth_session', oauth_resp.cookies)
        self.assertTrue(oauth_resp.cookies['hub_oauth_session']['httponly'])

        # Both guest threads are now owned by the OAuth user and visible via GET /api/threads
        threads_resp = self.client.get('/api/threads')
        self.assertEqual(threads_resp.status_code, 200)
        returned_ids = {t['id'] for t in threads_resp.json()['threads']}
        self.assertEqual(returned_ids, {t1.json()['id'], t2.json()['id']})
        self.assertTrue(all(t['owner_type'] == 'oauth' for t in threads_resp.json()['threads']))

        # GET /api/auth/me reflects OAuth identity without Guest Sandbox limits
        me_resp = self.client.get('/api/auth/me')
        self.assertEqual(me_resp.status_code, 200)
        self.assertEqual(me_resp.json()['owner_type'], 'oauth')
        self.assertIsNone(me_resp.json()['quota'])

        # Idempotent replay with the same token + old guest cookie does not duplicate threads or users
        self.client.cookies[VISITOR_COOKIE_NAME] = guest_cookie
        with override_settings(SUPABASE_JWT_SECRET=jwt_secret):
            replay_resp = self.client.post('/api/auth/oauth', {'access_token': token}, format='json')
        self.assertEqual(replay_resp.status_code, 200)
        self.assertEqual(HubUser.objects.filter(oauth_sub='google-oauth-sub-123').count(), 1)
        self.assertEqual(Thread.objects.filter(owner__oauth_sub='google-oauth-sub-123').count(), 2)

    def test_google_oauth_merge_transfers_workspace_sheet_and_rag_documents(self):
        import time

        from django.core.files.uploadedfile import SimpleUploadedFile

        from agents.capabilities import retrieve_rag_context
        from agents.models import RagDocument

        # Guest creates a thread, customizes WorkspaceSheet, and uploads a RAG PDF
        t1 = self.client.post('/api/threads', {'agent_id': 'sheets', 'title': 'Guest Sheet Thread'}, format='json')
        self.assertEqual(t1.status_code, 201)

        custom_rows = [
            {
                'id': 1,
                'service': 'Guest Custom Service',
                'category': 'AI',
                'monthly': '$42',
                'status': 'Active',
            }
        ]
        put_resp = self.client.put(
            '/api/sheets',
            {'sheet_name': 'Guest_Merged_Sheet', 'rows': custom_rows},
            format='json',
        )
        self.assertEqual(put_resp.status_code, 200)

        pdf_bytes = (
            b'%PDF-1.4\n'
            b'Guest sandbox knowledge about vector indexing must survive OAuth merge.\n'
            b'%%EOF\n'
        )
        pdf_file = SimpleUploadedFile('guest-knowledge.pdf', pdf_bytes, content_type='application/pdf')
        upload_resp = self.client.post('/api/rag/upload', {'file': pdf_file})
        self.assertEqual(upload_resp.status_code, 201)
        doc_id = upload_resp.json()['id']

        jwt_secret = 'test-supabase-jwt-secret-32-bytes-minimum'
        token = self._make_hs256_jwt(
            {
                'sub': 'google-oauth-merge-ws-rag-1',
                'email': 'ws-rag@example.com',
                'exp': int(time.time()) + 3600,
            },
            jwt_secret,
        )
        with override_settings(SUPABASE_JWT_SECRET=jwt_secret):
            oauth_resp = self.client.post('/api/auth/oauth', {'access_token': token}, format='json')
        self.assertEqual(oauth_resp.status_code, 200)

        # Transferred WorkspaceSheet is readable and updatable by the OAuth user
        sheet_resp = self.client.get('/api/sheets')
        self.assertEqual(sheet_resp.status_code, 200)
        self.assertEqual(sheet_resp.json()['mode'], 'oauth')
        self.assertEqual(sheet_resp.json()['sheet_name'], 'Guest_Merged_Sheet')
        self.assertEqual(sheet_resp.json()['rows'], custom_rows)

        updated_rows = custom_rows + [
            {
                'id': 2,
                'service': 'OAuth Added Service',
                'category': 'Storage',
                'monthly': '$15',
                'status': 'Review',
            }
        ]
        update_resp = self.client.put(
            '/api/sheets',
            {'sheet_name': 'Guest_Merged_Sheet', 'rows': updated_rows},
            format='json',
        )
        self.assertEqual(update_resp.status_code, 200)
        self.assertEqual(update_resp.json()['rows'], updated_rows)

        # Transferred RagDocument is owned by the OAuth user and still retrievable
        oauth_user = HubUser.objects.get(oauth_sub='google-oauth-merge-ws-rag-1')
        self.assertTrue(
            RagDocument.objects.filter(id=doc_id, owner=oauth_user).exists()
        )
        chunks = retrieve_rag_context(
            'vector indexing OAuth merge',
            attachment_ids=[doc_id],
            owner=oauth_user,
        )
        self.assertGreater(len(chunks), 0)
        self.assertEqual(chunks[0]['source'], 'guest-knowledge.pdf')

    def test_google_oauth_merge_resolves_conflicting_workspace_sheets_deterministically(self):
        import time
        from datetime import timedelta

        from django.utils import timezone

        from agents.models import WorkspaceSheet

        jwt_secret = 'test-supabase-jwt-secret-32-bytes-minimum'
        oauth_sub = 'google-oauth-conflict-sheet-1'
        token = self._make_hs256_jwt(
            {
                'sub': oauth_sub,
                'email': 'conflict@example.com',
                'exp': int(time.time()) + 3600,
            },
            jwt_secret,
        )

        # Case A: Existing OAuth user has an older sheet; Guest has a newer sheet -> Guest sheet wins
        oauth_user = HubUser.objects.create(
            owner_type=HubUser.OWNER_OAUTH,
            oauth_sub=oauth_sub,
            email='conflict@example.com',
        )
        older_oauth_rows = [{'id': 1, 'service': 'Old OAuth', 'category': 'AI', 'monthly': '$10', 'status': 'Active'}]
        oauth_sheet = WorkspaceSheet.objects.create(
            owner=oauth_user,
            sheet_name='OAuth_Older_Sheet',
            rows=older_oauth_rows,
        )
        WorkspaceSheet.objects.filter(pk=oauth_sheet.pk).update(
            updated_at=timezone.now() - timedelta(hours=2)
        )

        newer_guest_rows = [{'id': 1, 'service': 'New Guest', 'category': 'AI', 'monthly': '$99', 'status': 'Active'}]
        put_resp = self.client.put(
            '/api/sheets',
            {'sheet_name': 'Guest_Newer_Sheet', 'rows': newer_guest_rows},
            format='json',
        )
        self.assertEqual(put_resp.status_code, 200)

        with override_settings(SUPABASE_JWT_SECRET=jwt_secret):
            oauth_resp = self.client.post('/api/auth/oauth', {'access_token': token}, format='json')
        self.assertEqual(oauth_resp.status_code, 200)

        sheet_resp = self.client.get('/api/sheets')
        self.assertEqual(sheet_resp.status_code, 200)
        self.assertEqual(sheet_resp.json()['sheet_name'], 'Guest_Newer_Sheet')
        self.assertEqual(sheet_resp.json()['rows'], newer_guest_rows)

        # Case B: OAuth user has a newer sheet; a new Guest has an older sheet -> OAuth sheet wins
        self.client.post('/api/auth/logout')
        older_guest_rows = [{'id': 1, 'service': 'Stale Guest', 'category': 'AI', 'monthly': '$1', 'status': 'Review'}]
        put_old_guest = self.client.put(
            '/api/sheets',
            {'sheet_name': 'Guest_Older_Sheet', 'rows': older_guest_rows},
            format='json',
        )
        self.assertEqual(put_old_guest.status_code, 200)
        WorkspaceSheet.objects.filter(sheet_name='Guest_Older_Sheet').update(
            updated_at=timezone.now() - timedelta(hours=5)
        )

        with override_settings(SUPABASE_JWT_SECRET=jwt_secret):
            oauth_resp_2 = self.client.post('/api/auth/oauth', {'access_token': token}, format='json')
        self.assertEqual(oauth_resp_2.status_code, 200)

        sheet_resp_2 = self.client.get('/api/sheets')
        self.assertEqual(sheet_resp_2.status_code, 200)
        self.assertEqual(sheet_resp_2.json()['sheet_name'], 'Guest_Newer_Sheet')
        self.assertEqual(sheet_resp_2.json()['rows'], newer_guest_rows)

    def test_google_oauth_rejects_invalid_or_expired_jwt(self):
        with override_settings(SUPABASE_JWT_SECRET='test-supabase-jwt-secret-32-bytes-minimum'):
            bad_resp = self.client.post(
                '/api/auth/oauth',
                {'access_token': 'not.a.valid.jwt'},
                format='json',
            )
        self.assertEqual(bad_resp.status_code, 401)
        self.assertEqual(bad_resp.json()['code'], 'UNAUTHENTICATED')

    def test_oauth_lifts_guest_thread_limit_and_logout_clears_session(self):
        import time

        jwt_secret = 'test-supabase-jwt-secret-32-bytes-minimum'
        token = self._make_hs256_jwt(
            {'sub': 'google-oauth-sub-456', 'email': 'oauth@example.com', 'exp': int(time.time()) + 3600},
            jwt_secret,
        )
        with override_settings(SUPABASE_JWT_SECRET=jwt_secret):
            self.client.post('/api/auth/oauth', {'access_token': token}, format='json')

        # OAuth user can create 6 threads (exceeding Guest Sandbox limit of 5)
        for i in range(6):
            resp = self.client.post('/api/threads', {'agent_id': 'general', 'title': f'OAuth {i}'}, format='json')
            self.assertEqual(resp.status_code, 201)

        logout_resp = self.client.post('/api/auth/logout', HTTP_X_CORRELATION_ID='cor_logout_1')
        self.assertEqual(logout_resp.status_code, 204)
        self.assertEqual(logout_resp['X-Correlation-ID'], 'cor_logout_1')
        self.assertEqual(logout_resp.cookies['hub_oauth_session'].value, '')

        # Next visit returns a fresh Guest Sandbox without OAuth threads
        me_resp = self.client.get('/api/auth/me')
        self.assertEqual(me_resp.status_code, 200)
        self.assertEqual(me_resp.json()['owner_type'], 'public')
        self.assertEqual(self.client.get('/api/threads').json()['threads'], [])


class GuestSandboxTtlCleanupTests(APITestCase):
    def test_cleanup_expired_guests_purges_inactive_public_users_and_checkpoints_only(self):
        from datetime import timedelta

        from django.core.management import call_command
        from django.db import connection
        from django.utils import timezone

        now = timezone.now()
        expired_guest = HubUser.objects.create(owner_type=HubUser.OWNER_PUBLIC, visitor_id='vis_expired_15d')
        active_guest = HubUser.objects.create(owner_type=HubUser.OWNER_PUBLIC, visitor_id='vis_active_2d')
        old_oauth = HubUser.objects.create(
            owner_type=HubUser.OWNER_OAUTH,
            oauth_sub='google-sub-old-30d',
            email='old@example.com',
        )

        HubUser.objects.filter(id=expired_guest.id).update(last_active_at=now - timedelta(days=15))
        HubUser.objects.filter(id=active_guest.id).update(last_active_at=now - timedelta(days=2))
        HubUser.objects.filter(id=old_oauth.id).update(last_active_at=now - timedelta(days=30))

        expired_thread = Thread.objects.create(owner=expired_guest, agent_id='general', title='Expired')
        Turn.objects.create(thread=expired_thread, role='user', content='Stale message')
        active_thread = Thread.objects.create(owner=active_guest, agent_id='general', title='Active')
        oauth_thread = Thread.objects.create(owner=old_oauth, agent_id='general', title='OAuth Kept')

        expired_tid = str(expired_thread.thread_id)
        active_tid = str(active_thread.thread_id)
        with connection.cursor() as cursor:
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS checkpoints (
                    thread_id TEXT NOT NULL,
                    checkpoint_id TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS checkpoint_blobs (
                    thread_id TEXT NOT NULL,
                    channel TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS checkpoint_writes (
                    thread_id TEXT NOT NULL,
                    task_id TEXT NOT NULL
                );
                INSERT INTO checkpoints (thread_id, checkpoint_id) VALUES (%s, 'cp_exp'), (%s, 'cp_act');
                INSERT INTO checkpoint_blobs (thread_id, channel) VALUES (%s, 'messages');
                INSERT INTO checkpoint_writes (thread_id, task_id) VALUES (%s, 'task_exp');
                """,
                [expired_tid, active_tid, expired_tid, expired_tid],
            )

        call_command('cleanup_expired_guests')

        self.assertFalse(HubUser.objects.filter(id=expired_guest.id).exists())
        self.assertFalse(Thread.objects.filter(thread_id=expired_tid).exists())
        self.assertFalse(Turn.objects.filter(thread_id=expired_tid).exists())

        self.assertTrue(HubUser.objects.filter(id=active_guest.id).exists())
        self.assertTrue(Thread.objects.filter(thread_id=active_tid).exists())
        self.assertTrue(HubUser.objects.filter(id=old_oauth.id).exists())
        self.assertTrue(Thread.objects.filter(thread_id=oauth_thread.thread_id).exists())

        with connection.cursor() as cursor:
            cursor.execute('SELECT COUNT(*) FROM checkpoints WHERE thread_id = %s', [expired_tid])
            self.assertEqual(cursor.fetchone()[0], 0)
            cursor.execute('SELECT COUNT(*) FROM checkpoint_blobs WHERE thread_id = %s', [expired_tid])
            self.assertEqual(cursor.fetchone()[0], 0)
            cursor.execute('SELECT COUNT(*) FROM checkpoint_writes WHERE thread_id = %s', [expired_tid])
            self.assertEqual(cursor.fetchone()[0], 0)
            cursor.execute('SELECT COUNT(*) FROM checkpoints WHERE thread_id = %s', [active_tid])
            self.assertEqual(cursor.fetchone()[0], 1)
