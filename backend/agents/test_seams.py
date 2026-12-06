import base64
import io
import json
import time
import uuid

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from django.test import TestCase

from agents.models import HubUser, Thread


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b'=').decode('ascii')


def _int_to_b64url(value: int) -> str:
    length = (value.bit_length() + 7) // 8
    return _b64url(value.to_bytes(length, 'big'))


class IdentitySeamTests(TestCase):
    def setUp(self):
        self.guest_user = HubUser.objects.create(
            owner_type=HubUser.OWNER_PUBLIC,
            visitor_id=f'vis_{uuid.uuid4().hex}',
        )
        self.oauth_user = HubUser.objects.create(
            owner_type=HubUser.OWNER_OAUTH,
            oauth_sub=f'oauth_{uuid.uuid4().hex}',
            email='oauth@example.com',
        )

    def test_guest_thread_limit_enforced_and_oauth_allowed(self):
        from agents.identity import (
            GUEST_THREADS_LIMIT,
            GuestQuotaExceededError,
            assert_can_create_thread,
        )

        for idx in range(GUEST_THREADS_LIMIT):
            assert_can_create_thread(self.guest_user)
            Thread.objects.create(
                owner=self.guest_user,
                agent_id=Thread.AGENT_GENERAL,
                title=f'Guest thread {idx}',
            )

        with self.assertRaises(GuestQuotaExceededError):
            assert_can_create_thread(self.guest_user)

        for idx in range(GUEST_THREADS_LIMIT + 1):
            assert_can_create_thread(self.oauth_user)
            Thread.objects.create(
                owner=self.oauth_user,
                agent_id=Thread.AGENT_GENERAL,
                title=f'OAuth thread {idx}',
            )

    def test_guest_turn_limit_and_consume_quota(self):
        from agents.identity import (
            GUEST_THREADS_LIMIT,
            GUEST_TURNS_LIMIT,
            GuestQuotaExceededError,
            assert_can_start_turn,
            consume_turn_quota,
        )

        assert_can_start_turn(self.guest_user, is_new_thread=True)
        consume_turn_quota(self.guest_user)
        self.guest_user.refresh_from_db()
        self.assertEqual(self.guest_user.turns_used_24h, 1)

        # Exhaust turns limit
        self.guest_user.turns_used_24h = GUEST_TURNS_LIMIT
        self.guest_user.save(update_fields=['turns_used_24h'])
        with self.assertRaises(GuestQuotaExceededError):
            assert_can_start_turn(self.guest_user, is_new_thread=False)

        # Reset turns, exhaust threads limit on new thread
        self.guest_user.turns_used_24h = 0
        self.guest_user.save(update_fields=['turns_used_24h'])
        for idx in range(GUEST_THREADS_LIMIT):
            Thread.objects.create(
                owner=self.guest_user,
                agent_id=Thread.AGENT_GENERAL,
                title=f'Thread {idx}',
            )
        assert_can_start_turn(self.guest_user, is_new_thread=False)
        with self.assertRaises(GuestQuotaExceededError):
            assert_can_start_turn(self.guest_user, is_new_thread=True)

        # OAuth user is never blocked and consume_turn_quota is a no-op
        self.oauth_user.turns_used_24h = GUEST_TURNS_LIMIT + 5
        self.oauth_user.save(update_fields=['turns_used_24h'])
        assert_can_start_turn(self.oauth_user, is_new_thread=True)
        consume_turn_quota(self.oauth_user)
        self.oauth_user.refresh_from_db()
        self.assertEqual(self.oauth_user.turns_used_24h, GUEST_TURNS_LIMIT + 5)

    def test_verify_supabase_jwt_accepts_injected_jwks_fetcher(self):
        from agents.identity import OAuthVerificationError, verify_supabase_jwt

        private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        public_numbers = private_key.public_key().public_numbers()
        kid = 'test-key-1'

        header = {'alg': 'RS256', 'typ': 'JWT', 'kid': kid}
        payload = {
            'sub': 'supabase-user-123',
            'email': 'user@example.com',
            'exp': int(time.time()) + 300,
        }
        signing_input = f'{_b64url(json.dumps(header).encode())}.{_b64url(json.dumps(payload).encode())}'
        signature = private_key.sign(
            signing_input.encode('ascii'),
            padding.PKCS1v15(),
            hashes.SHA256(),
        )
        token = f'{signing_input}.{_b64url(signature)}'

        jwks = {
            'keys': [
                {
                    'kty': 'RSA',
                    'kid': kid,
                    'n': _int_to_b64url(public_numbers.n),
                    'e': _int_to_b64url(public_numbers.e),
                }
            ]
        }
        claims = verify_supabase_jwt(token, jwks_fetcher=lambda _url: jwks)
        self.assertEqual(claims['sub'], 'supabase-user-123')
        self.assertEqual(claims['email'], 'user@example.com')

        with self.assertRaises(OAuthVerificationError):
            verify_supabase_jwt(token, jwks_fetcher=lambda _url: {'keys': []})


class VectorStoreSeamTests(TestCase):
    def setUp(self):
        self.hub_user = HubUser.objects.create(
            owner_type=HubUser.OWNER_PUBLIC,
            visitor_id=f'vis_{uuid.uuid4().hex}',
        )

    def test_pgvector_adapter_index_and_retrieve_ranking(self):
        from agents.vector_store import PgVectorAdapter, get_vector_store

        adapter = get_vector_store('pgvector')
        self.assertIsInstance(adapter, PgVectorAdapter)

        doc = adapter.index_document(
            owner=self.hub_user,
            name='architecture.pdf',
            pages=2,
            size_label='12 KB',
            chunks=[
                'Django REST framework handles HTTP routing and validation.',
                'Hybrid retrieval latency drops below 40ms with pgvector HNSW.',
                'React Vite frontend renders streaming SSE tokens.',
            ],
        )
        self.assertEqual(doc.vector_store, 'pgvector')
        self.assertEqual(doc.chunks, 3)

        results = adapter.retrieve(
            'hybrid retrieval latency pgvector',
            attachment_ids=[str(doc.id)],
            owner=self.hub_user,
            max_chunks=2,
        )
        self.assertEqual(len(results), 2)
        self.assertIn('pgvector HNSW', results[0]['content'])
        self.assertEqual(results[0]['source'], 'architecture.pdf')
        self.assertEqual(results[0]['vector_store'], 'pgvector')

    def test_pgvector_adapter_retrieve_scopes_to_owner_and_fails_closed(self):
        from agents.models import HubUser
        from agents.vector_store import get_vector_store

        adapter = get_vector_store('pgvector')
        other_user = HubUser.objects.create(
            owner_type=HubUser.OWNER_PUBLIC,
            visitor_id=f'vis_{uuid.uuid4().hex}',
        )

        own_doc = adapter.index_document(
            owner=self.hub_user,
            name='own.pdf',
            pages=1,
            size_label='4 KB',
            chunks=['Owner alpha secret roadmap for Q4 launch.'],
        )
        foreign_doc = adapter.index_document(
            owner=other_user,
            name='foreign.pdf',
            pages=1,
            size_label='4 KB',
            chunks=['Foreign beta confidential roadmap for Q4 launch.'],
        )

        scoped_results = adapter.retrieve(
            'roadmap Q4 launch',
            attachment_ids=[str(own_doc.id), str(foreign_doc.id)],
            owner=self.hub_user,
            max_chunks=5,
        )
        self.assertEqual(len(scoped_results), 1)
        self.assertEqual(scoped_results[0]['source'], 'own.pdf')
        self.assertIn('Owner alpha', scoped_results[0]['content'])

        unscoped_results = adapter.retrieve(
            'roadmap Q4 launch',
            attachment_ids=[str(own_doc.id), str(foreign_doc.id)],
            max_chunks=5,
        )
        self.assertEqual(unscoped_results, [])

    def test_extract_document_chunks_handles_text_fallback(self):
        from agents.vector_store import extract_document_chunks

        fake_pdf = io.BytesIO(
            b'%PDF-1.4\n1 0 obj\nHybrid retrieval architecture notes.\n%%EOF\n'
        )
        fake_pdf.name = 'notes.pdf'
        pages, chunks = extract_document_chunks(fake_pdf, chunk_size=20)
        self.assertGreaterEqual(pages, 1)
        self.assertGreaterEqual(len(chunks), 2)
        self.assertTrue(all(len(chunk) <= 20 for chunk in chunks))


class MultimodalSeamTests(TestCase):
    def test_in_memory_attachment_store_evicts_oldest(self):
        from agents.multimodal import InMemoryAttachmentStore

        store = InMemoryAttachmentStore(max_items=2)
        first = store.store('one.png', 'image/png', b'111')
        second = store.store('two.png', 'image/png', b'222')
        third = store.store('three.png', 'image/png', b'333')

        self.assertIsNone(store.get(first['id']))
        self.assertIsNotNone(store.get(second['id']))
        self.assertEqual(store.get(third['id'])['filename'], 'three.png')

    def test_image_provider_seam_and_injected_provider(self):
        from agents.multimodal import (
            GoogleImagenProvider,
            OpenAiImageProvider,
            generate_image_for_prompt,
            get_image_provider,
        )

        self.assertIsInstance(get_image_provider('openai'), OpenAiImageProvider)
        self.assertIsInstance(get_image_provider('google'), GoogleImagenProvider)
        self.assertIsInstance(get_image_provider('gemini'), GoogleImagenProvider)

        class FakeImageProvider:
            provider_name = 'fake'
            model_name = 'fake-model-1'

            def generate(self, prompt: str) -> str | None:
                return f'https://cdn.example.com/generated?q={prompt}'

        result = generate_image_for_prompt(
            'A sunlit studio',
            image_provider=FakeImageProvider(),
        )
        self.assertEqual(result['provider'], 'fake')
        self.assertEqual(result['model'], 'fake-model-1')
        self.assertIn('https://cdn.example.com/generated?q=A sunlit studio', result['artifact']['content'])

    def test_verify_supabase_jwt_reports_missing_supabase_url_for_asymmetric_alg(self):
        import base64
        import json
        from unittest.mock import patch

        from agents.identity import OAuthVerificationError, verify_supabase_jwt

        header = base64.urlsafe_b64encode(json.dumps({'alg': 'ES256', 'typ': 'JWT'}).encode()).decode().rstrip('=')
        payload = base64.urlsafe_b64encode(json.dumps({'sub': 'u_1'}).encode()).decode().rstrip('=')
        token = f'{header}.{payload}.sig'

        with patch.dict('os.environ', {'ENV_SUPABASE_URL': '', 'SUPABASE_URL': ''}):
            with self.settings(SUPABASE_URL=''):
                with self.assertRaises(OAuthVerificationError) as ctx:
                    verify_supabase_jwt(token)
        self.assertIn('SUPABASE_URL is not configured', str(ctx.exception))
