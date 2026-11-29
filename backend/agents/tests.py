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
