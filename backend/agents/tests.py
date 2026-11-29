from django.test import SimpleTestCase, override_settings
from rest_framework.test import APITestCase

from agents.checks import check_no_sqlite_database
from agents.identity import VISITOR_COOKIE_NAME
from agents.models import HubUser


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
