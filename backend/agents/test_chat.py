import json
from unittest.mock import patch

from rest_framework.test import APITestCase

from agents.models import HubUser, Thread, Turn


class _StubLlm:
    """Minimal streaming LLM stub that records message batches passed to `stream`."""

    def __init__(self, reply: str = 'Stub reply.') -> None:
        self.reply = reply
        self.captured_messages: list[list[object]] = []

    def stream(self, messages):
        self.captured_messages.append(list(messages))
        yield type('Chunk', (), {'content': self.reply})()


class ChatEndpointTests(APITestCase):
    def test_preflight_rejects_capability_mismatch_with_400_and_fallback(self):
        with patch.dict(
            'os.environ',
            {
                'GEMINI_API_KEY': 'test-gemini-key',
                'GROQ_API_KEY': 'test-groq-key',
            },
            clear=False,
        ):
            response = self.client.post(
                '/api/chat',
                {
                    'agent_id': 'food',
                    'model_id': 'groq-llama-3.3-70b',
                    'message': 'Analyze this meal photo',
                    'toggles': {'web_search': False, 'rag': False, 'voice_auto_speak': False},
                },
                format='json',
                HTTP_X_CORRELATION_ID='cor_cap_1',
            )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response['X-Correlation-ID'], 'cor_cap_1')
        data = response.json()
        self.assertEqual(data['code'], 'CAPABILITY_MISMATCH')
        self.assertEqual(data['id_correlation'], 'cor_cap_1')
        self.assertEqual(data['suggested_fallback_model_id'], 'gemini-2.5-flash')
        self.assertEqual(Thread.objects.count(), 0)
        self.assertEqual(Turn.objects.count(), 0)

    def test_preflight_returns_503_local_runtime_offline_with_fallback(self):
        with patch.dict(
            'os.environ',
            {'GEMINI_API_KEY': 'test-gemini-key', 'ENV_LOCAL_LLM_BASE_URL': ''},
            clear=False,
        ):
            response = self.client.post(
                '/api/chat',
                {
                    'agent_id': 'general',
                    'model_id': 'ollama/qwen2.5:14b',
                    'message': 'Hello local model',
                    'toggles': {'web_search': False, 'rag': False, 'voice_auto_speak': False},
                },
                format='json',
                HTTP_X_CORRELATION_ID='cor_offline_1',
            )

        self.assertEqual(response.status_code, 503)
        self.assertEqual(response['X-Correlation-ID'], 'cor_offline_1')
        data = response.json()
        self.assertEqual(data['code'], 'LOCAL_RUNTIME_OFFLINE')
        self.assertEqual(data['id_correlation'], 'cor_offline_1')
        self.assertEqual(data['suggested_fallback_model_id'], 'gemini-2.5-flash')

    def test_preflight_enforces_guest_sandbox_turn_and_thread_limits(self):
        me = self.client.get('/api/auth/me')
        visitor = HubUser.objects.get(visitor_id=me.json()['owner_id'])

        # 1) Exceed 15 turns / 24h
        visitor.turns_used_24h = 15
        visitor.save(update_fields=['turns_used_24h'])
        with patch.dict('os.environ', {'GEMINI_API_KEY': 'test-gemini-key'}, clear=False):
            resp_turns = self.client.post(
                '/api/chat',
                {
                    'agent_id': 'general',
                    'model_id': 'gemini-2.5-flash',
                    'message': 'One more turn',
                    'toggles': {'web_search': False, 'rag': False, 'voice_auto_speak': False},
                },
                format='json',
            )
        self.assertEqual(resp_turns.status_code, 429)
        self.assertEqual(resp_turns.json()['code'], 'RATE_LIMITED')

        # 2) Exceed 5 active threads
        visitor.turns_used_24h = 0
        visitor.save(update_fields=['turns_used_24h'])
        for i in range(5):
            Thread.objects.create(owner=visitor, agent_id='general', title=f'Thread {i}')

        with patch.dict('os.environ', {'GEMINI_API_KEY': 'test-gemini-key'}, clear=False):
            resp_threads = self.client.post(
                '/api/chat',
                {
                    'agent_id': 'general',
                    'model_id': 'gemini-2.5-flash',
                    'message': 'Sixth thread',
                    'toggles': {'web_search': False, 'rag': False, 'voice_auto_speak': False},
                },
                format='json',
            )
        self.assertEqual(resp_threads.status_code, 429)
        self.assertEqual(resp_threads.json()['code'], 'RATE_LIMITED')

    def test_sse_streaming_persists_model_stamped_turn_and_refines_turn1_title(self):
        stub_events = [
            {'type': 'token.delta', 'delta': 'Here is '},
            {'type': 'token.delta', 'delta': 'the Python script.'},
            {
                'type': 'artifact.ready',
                'artifact': {
                    'id': 'art_1',
                    'kind': 'code',
                    'title': 'main.py',
                    'path': 'src/main.py',
                    'language': 'python',
                    'content': 'print("hello")',
                },
            },
        ]

        with (
            patch.dict('os.environ', {'GEMINI_API_KEY': 'test-gemini-key'}, clear=False),
            patch('agents.views.stream_chat_completion', return_value=iter(stub_events)),
        ):
            response = self.client.post(
                '/api/chat',
                {
                    'agent_id': 'coding',
                    'model_id': 'gemini-2.5-flash',
                    'message': 'write a python script to parse csv files quickly',
                    'toggles': {'web_search': False, 'rag': False, 'voice_auto_speak': False},
                },
                format='json',
                HTTP_X_CORRELATION_ID='cor_sse_1',
            )
            raw_body = b''.join(response.streaming_content).decode('utf-8')

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response['Content-Type'].startswith('text/event-stream'))
        self.assertEqual(response['X-Correlation-ID'], 'cor_sse_1')
        frames = [
            json.loads(line[5:].strip())
            for frame in raw_body.strip().split('\n\n')
            for line in frame.split('\n')
            if line.startswith('data:') and line[5:].strip() != '[DONE]'
        ]

        event_types = [f['type'] for f in frames]
        self.assertEqual(
            event_types,
            ['turn.started', 'token.delta', 'token.delta', 'artifact.ready', 'turn.completed'],
        )
        self.assertEqual(frames[0]['id_correlation'], 'cor_sse_1')

        completed = frames[-1]
        self.assertEqual(completed['turn']['content'], 'Here is the Python script.')
        self.assertEqual(completed['turn']['model_id'], 'gemini-2.5-flash')
        self.assertEqual(completed['turn']['model_name'], 'Gemini 2.5 Flash')
        self.assertEqual(completed['turn']['model_tier'], 'cloud')
        self.assertGreaterEqual(completed['turn']['latency_ms'], 1)
        self.assertEqual(len(completed['turn']['artifacts']), 1)
        self.assertEqual(completed['refined_title'], 'Write a python script to parse')

        thread = Thread.objects.get(thread_id=completed['thread_id'])
        self.assertEqual(thread.title, 'Write a python script to parse')
        self.assertEqual(thread.turns.count(), 2)
        visitor = thread.owner
        visitor.refresh_from_db()
        self.assertEqual(visitor.turns_used_24h, 1)

    def test_custom_title_is_preserved_on_turn1_and_midstream_error_emits_turn_failed(self):
        me = self.client.get('/api/auth/me')
        visitor = HubUser.objects.get(visitor_id=me.json()['owner_id'])
        thread = Thread.objects.create(
            owner=visitor,
            agent_id='general',
            title='My Custom Title',
            is_title_custom=True,
        )

        with (
            patch.dict('os.environ', {'GEMINI_API_KEY': 'test-gemini-key'}, clear=False),
            patch(
                'agents.views.stream_chat_completion',
                return_value=iter([{'type': 'token.delta', 'delta': 'Hello!'}]),
            ),
        ):
            resp_ok = self.client.post(
                '/api/chat',
                {
                    'thread_id': str(thread.thread_id),
                    'agent_id': 'general',
                    'model_id': 'gemini-2.5-flash',
                    'message': 'First message in custom thread',
                    'toggles': {'web_search': False, 'rag': False, 'voice_auto_speak': False},
                },
                format='json',
            )
            raw_ok = b''.join(resp_ok.streaming_content).decode('utf-8')
        thread.refresh_from_db()
        self.assertEqual(thread.title, 'My Custom Title')
        self.assertNotIn('refined_title', raw_ok)

        def failing_stream(**kwargs):
            yield {'type': 'token.delta', 'delta': 'Partial'}
            raise RuntimeError('Upstream connection reset')

        with (
            patch.dict('os.environ', {'GEMINI_API_KEY': 'test-gemini-key'}, clear=False),
            patch('agents.views.stream_chat_completion', side_effect=failing_stream),
        ):
            resp_err = self.client.post(
                '/api/chat',
                {
                    'thread_id': str(thread.thread_id),
                    'agent_id': 'general',
                    'model_id': 'gemini-2.5-flash',
                    'message': 'Second message',
                    'toggles': {'web_search': False, 'rag': False, 'voice_auto_speak': False},
                },
                format='json',
            )
            raw_err = b''.join(resp_err.streaming_content).decode('utf-8')
        self.assertIn('"type": "turn.failed"', raw_err)
        self.assertIn('Upstream connection reset', raw_err)

    def test_pre_llm_capability_toggles_execute_for_model_without_tool_calling(self):
        captured_messages = []

        class StubLlm:
            def stream(self, messages):
                captured_messages.extend(messages)
                yield type('Chunk', (), {'content': 'Synthesized answer with web & RAG.'})()

        stub_catalog = {
            'cloud': [],
            'local': [
                {
                    'id': 'ollama/deepseek-r1:8b',
                    'name': 'deepseek-r1:8b',
                    'provider': 'Ollama',
                    'tier': 'local',
                    'runtime': 'ollama',
                    'available': True,
                    'capabilities': {
                        'tools': False,
                        'vision': False,
                        'fast': False,
                        'reasoning': True,
                    },
                    'context_window': '32K',
                }
            ],
            'local_runtime': {'status': 'online', 'engine': 'ollama', 'cached_at': '2026-11-29T14:30:00Z'},
        }

        with (
            patch('agents.views.get_models_catalog', return_value=stub_catalog),
            patch(
                'agents.capabilities.search_web_context',
                return_value=[{'title': 'AI Hub Docs', 'snippet': 'Pre-LLM search result 42'}],
            ) as mock_web,
            patch(
                'agents.capabilities.retrieve_rag_context',
                return_value=[{'source': 'architecture.pdf', 'content': 'RAG chunk alpha-9'}],
            ) as mock_rag,
            patch('agents.llm_factory.create_chat_model', return_value=StubLlm()),
        ):
            response = self.client.post(
                '/api/chat',
                {
                    'agent_id': 'general',
                    'model_id': 'ollama/deepseek-r1:8b',
                    'message': 'Summarize the latest architecture updates',
                    'toggles': {'web_search': True, 'rag': True, 'voice_auto_speak': True},
                },
                format='json',
            )
            raw_body = b''.join(response.streaming_content).decode('utf-8')

        self.assertEqual(response.status_code, 200)
        mock_web.assert_called_once()
        mock_rag.assert_called_once()
        system_content = captured_messages[0].content
        self.assertIn('Pre-LLM search result 42', system_content)
        self.assertIn('RAG chunk alpha-9', system_content)
        self.assertIn('spoken', system_content.lower())
        self.assertIn('Synthesized answer with web & RAG.', raw_body)

    def test_food_vision_routes_to_selected_model_and_image_gen_routes_to_multimodal_provider(self):
        class StubVisionLlm:
            def stream(self, messages):
                yield type('Chunk', (), {'content': 'Estimated 540 kcal, 32g protein.'})()

        with (
            patch.dict(
                'os.environ',
                {'GEMINI_API_KEY': 'test-gemini-key', 'GROQ_API_KEY': 'test-groq-key'},
                clear=False,
            ),
            patch('agents.llm_factory.create_chat_model', return_value=StubVisionLlm()) as mock_llm,
            patch('agents.multimodal.generate_image_for_prompt') as mock_image_gen,
        ):
            food_resp = self.client.post(
                '/api/chat',
                {
                    'agent_id': 'food',
                    'model_id': 'gemini-2.5-flash',
                    'message': 'Estimate macros for grilled salmon and rice',
                    'toggles': {'web_search': False, 'rag': False, 'voice_auto_speak': False},
                },
                format='json',
            )
            food_body = b''.join(food_resp.streaming_content).decode('utf-8')

        self.assertEqual(food_resp.status_code, 200)
        mock_llm.assert_called_once()
        self.assertEqual(mock_llm.call_args[0][0]['id'], 'gemini-2.5-flash')
        mock_image_gen.assert_not_called()
        self.assertIn('Estimated 540 kcal, 32g protein.', food_body)

        stub_image_result = {
            'provider': 'openai',
            'model': 'dall-e-3',
            'summary': 'Generated studio product render via OpenAI DALL-E 3.',
            'artifact': {
                'id': 'img_1',
                'kind': 'preview',
                'title': 'generated-image.html',
                'content': '<img src="https://example.com/studio.png" alt="Studio render" />',
            },
        }
        with (
            patch.dict(
                'os.environ',
                {'GROQ_API_KEY': 'test-groq-key', 'IMAGE_PROVIDER': 'openai'},
                clear=False,
            ),
            patch('agents.llm_factory.create_chat_model') as mock_llm_img,
            patch(
                'agents.multimodal.generate_image_for_prompt',
                return_value=stub_image_result,
            ) as mock_image_gen_2,
        ):
            img_resp = self.client.post(
                '/api/chat',
                {
                    'agent_id': 'image',
                    'model_id': 'groq-llama-3.3-70b',
                    'message': 'Minimalist espresso machine on travertine counter',
                    'toggles': {'web_search': False, 'rag': False, 'voice_auto_speak': False},
                },
                format='json',
            )
            img_body = b''.join(img_resp.streaming_content).decode('utf-8')

        self.assertEqual(img_resp.status_code, 200)
        mock_llm_img.assert_not_called()
        mock_image_gen_2.assert_called_once()
        self.assertEqual(mock_image_gen_2.call_args.kwargs.get('provider'), 'openai')
        self.assertIn('Generated studio product render via OpenAI DALL-E 3.', img_body)
        self.assertIn('"type": "artifact.ready"', img_body)

    def test_unknown_cloud_model_returns_400_even_when_local_runtime_offline(self):
        offline_catalog = {
            'cloud': [
                {
                    'id': 'gemini-2.5-flash',
                    'name': 'Gemini 2.5 Flash',
                    'provider': 'Google',
                    'tier': 'cloud',
                    'runtime': 'cloud',
                    'available': True,
                    'capabilities': {'tools': True, 'vision': True, 'fast': True, 'reasoning': False},
                }
            ],
            'local': [],
            'local_runtime': {'status': 'offline', 'engine': None},
        }
        with patch('agents.views.get_models_catalog', return_value=offline_catalog):
            cloud_resp = self.client.post(
                '/api/chat',
                {
                    'agent_id': 'general',
                    'model_id': 'nonexistent-cloud-model',
                    'message': 'Hello',
                },
                format='json',
            )
            local_resp = self.client.post(
                '/api/chat',
                {
                    'agent_id': 'general',
                    'model_id': 'local/qwen2.5:14b',
                    'message': 'Hello',
                },
                format='json',
            )

        self.assertEqual(cloud_resp.status_code, 400)
        self.assertEqual(cloud_resp.json()['code'], 'UNKNOWN_MODEL')
        self.assertEqual(local_resp.status_code, 503)
        self.assertEqual(local_resp.json()['code'], 'LOCAL_RUNTIME_OFFLINE')

    def test_chat_rag_retrieval_works_across_threads_for_same_visitor_and_excludes_foreign_docs(self):
        from django.core.files.uploadedfile import SimpleUploadedFile
        from rest_framework.test import APIClient

        stub_llm = _StubLlm(reply='Grounded reply.')

        client_a = APIClient()
        client_b = APIClient()

        pdf_bytes = (
            b'%PDF-1.4\n'
            b'Project Aurora secret launch code is TITAN-774.\n'
            b'%%EOF\n'
        )
        upload_resp = client_a.post(
            '/api/rag/upload',
            {'file': SimpleUploadedFile('aurora.pdf', pdf_bytes, content_type='application/pdf')},
        )
        self.assertEqual(upload_resp.status_code, 201)
        doc_a_id = upload_resp.json()['id']

        with patch('agents.llm_factory.create_chat_model', return_value=stub_llm):
            # Thread 1 for Guest A
            resp_t1 = client_a.post(
                '/api/chat',
                {
                    'agent_id': 'general',
                    'model_id': 'gemini-2.5-flash',
                    'message': 'What is the Project Aurora launch code?',
                    'toggles': {'web_search': False, 'rag': True, 'voice_auto_speak': False},
                    'attachment_ids': [doc_a_id],
                },
                format='json',
            )
            body_t1 = b''.join(resp_t1.streaming_content).decode('utf-8')
            self.assertEqual(resp_t1.status_code, 200)
            self.assertIn('TITAN-774', stub_llm.captured_messages[-1][0].content)
            self.assertIn('"kind": "rag_doc"', body_t1)

            # Thread 2 (new thread) for Guest A referencing the same doc_a_id
            resp_t2 = client_a.post(
                '/api/chat',
                {
                    'agent_id': 'general',
                    'model_id': 'gemini-2.5-flash',
                    'message': 'Repeat the Project Aurora launch code.',
                    'toggles': {'web_search': False, 'rag': True, 'voice_auto_speak': False},
                    'attachment_ids': [doc_a_id],
                },
                format='json',
            )
            body_t2 = b''.join(resp_t2.streaming_content).decode('utf-8')
            self.assertEqual(resp_t2.status_code, 200)
            self.assertIn('TITAN-774', stub_llm.captured_messages[-1][0].content)
            self.assertIn('"kind": "rag_doc"', body_t2)

            # Foreign Guest B referencing Guest A's doc_a_id must receive no chunks
            resp_b = client_b.post(
                '/api/chat',
                {
                    'agent_id': 'general',
                    'model_id': 'gemini-2.5-flash',
                    'message': 'What is the Project Aurora launch code?',
                    'toggles': {'web_search': False, 'rag': True, 'voice_auto_speak': False},
                    'attachment_ids': [doc_a_id],
                },
                format='json',
            )
            body_b = b''.join(resp_b.streaming_content).decode('utf-8')
            self.assertEqual(resp_b.status_code, 200)
            self.assertNotIn('TITAN-774', stub_llm.captured_messages[-1][0].content)
            self.assertNotIn('"kind": "rag_doc"', body_b)

    def test_chat_rag_retrieval_isolates_authenticated_visitor_identity(self):
        import uuid

        from rest_framework.test import APIClient

        from agents.identity import OAUTH_SESSION_COOKIE_NAME, sign_oauth_session
        from agents.models import HubUser, RagDocument

        stub_llm = _StubLlm(reply='Authenticated reply.')

        oauth_user_1 = HubUser.objects.create(
            owner_type=HubUser.OWNER_OAUTH,
            oauth_sub=str(uuid.uuid4()),
            email='user1@example.com',
        )
        oauth_user_2 = HubUser.objects.create(
            owner_type=HubUser.OWNER_OAUTH,
            oauth_sub=str(uuid.uuid4()),
            email='user2@example.com',
        )
        guest_user = HubUser.objects.create(
            owner_type=HubUser.OWNER_PUBLIC,
            visitor_id=f'vis_{uuid.uuid4().hex}',
        )

        doc_1 = RagDocument.objects.create(
            owner=oauth_user_1,
            name='user1-notes.pdf',
            content_chunks=['User1 private architecture token OMEGA-111.'],
        )
        doc_2 = RagDocument.objects.create(
            owner=oauth_user_2,
            name='user2-notes.pdf',
            content_chunks=['User2 private architecture token SIGMA-222.'],
        )
        doc_guest = RagDocument.objects.create(
            owner=guest_user,
            name='guest-notes.pdf',
            content_chunks=['Guest private architecture token DELTA-333.'],
        )

        auth_client = APIClient()
        auth_client.cookies[OAUTH_SESSION_COOKIE_NAME] = sign_oauth_session(str(oauth_user_1.id))

        with patch('agents.llm_factory.create_chat_model', return_value=stub_llm):
            resp = auth_client.post(
                '/api/chat',
                {
                    'agent_id': 'general',
                    'model_id': 'gemini-2.5-flash',
                    'message': 'List the private architecture tokens.',
                    'toggles': {'web_search': False, 'rag': True, 'voice_auto_speak': False},
                    'attachment_ids': [str(doc_1.id), str(doc_2.id), str(doc_guest.id)],
                },
                format='json',
            )
            b''.join(resp.streaming_content)

        self.assertEqual(resp.status_code, 200)
        system_content = stub_llm.captured_messages[-1][0].content
        self.assertIn('OMEGA-111', system_content)
        self.assertNotIn('SIGMA-222', system_content)
        self.assertNotIn('DELTA-333', system_content)
