import io
import json
import os
import urllib.error
from unittest.mock import patch

from django.core.cache import cache
from rest_framework.test import APITestCase


def _fake_http_json_response(payload: dict) -> io.BytesIO:
    return io.BytesIO(json.dumps(payload).encode('utf-8'))


class ModelsCatalogEndpointTests(APITestCase):
    def setUp(self):
        cache.clear()

    @patch.dict(
        os.environ,
        {
            'GEMINI_API_KEY': 'test-gemini-key',
            'GROQ_API_KEY': '',
            'XAI_API_KEY': '',
            'OPENAI_API_KEY': 'test-openai-key',
            'ENV_LOCAL_LLM_BASE_URL': '',
        },
        clear=False,
    )
    def test_get_models_returns_cloud_availability_from_server_env_and_offline_local_when_unconfigured(self):
        response = self.client.get('/api/models', HTTP_X_CORRELATION_ID='cor_models_1')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['X-Correlation-ID'], 'cor_models_1')

        data = response.json()
        self.assertIn('cloud', data)
        self.assertIn('local', data)
        self.assertIn('local_runtime', data)

        cloud_by_id = {item['id']: item for item in data['cloud']}
        self.assertTrue(cloud_by_id['gemini-2.5-flash']['available'])
        self.assertTrue(cloud_by_id['gemini-2.5-pro']['available'])
        self.assertTrue(cloud_by_id['openai-gpt-4o']['available'])
        self.assertFalse(cloud_by_id['groq-llama-3.3-70b']['available'])
        self.assertFalse(cloud_by_id['grok-2']['available'])

        self.assertEqual(data['local'], [])
        self.assertEqual(data['local_runtime']['status'], 'offline')

    @patch.dict(
        os.environ,
        {
            'ENV_LOCAL_LLM_BASE_URL': 'http://localhost:11434',
            'ENV_LOCAL_MODEL_OVERRIDES': json.dumps(
                {'custom-fin:latest': {'tools': True, 'vision': False, 'fast': True}}
            ),
        },
        clear=False,
    )
    @patch('agents.model_catalog.urllib.request.urlopen')
    def test_probes_ollama_tags_and_classifies_capabilities_and_overrides(self, mock_urlopen):
        mock_urlopen.return_value = _fake_http_json_response(
            {
                'models': [
                    {'name': 'qwen2.5-vl:7b'},
                    {'name': 'qwen2.5:14b'},
                    {'name': 'llama3.2:3b'},
                    {'name': 'deepseek-r1:8b'},
                    {'name': 'custom-fin:latest'},
                    {'name': 'unknown-model:1b'},
                ]
            }
        )

        response = self.client.get('/api/models')
        self.assertEqual(response.status_code, 200)

        data = response.json()
        self.assertEqual(data['local_runtime']['status'], 'online')
        self.assertEqual(data['local_runtime']['engine'], 'ollama')
        self.assertIsNotNone(data['local_runtime']['cached_at'])

        local_by_id = {item['id']: item for item in data['local']}
        self.assertEqual(
            local_by_id['ollama/qwen2.5-vl:7b']['capabilities'],
            {'tools': True, 'vision': True, 'fast': False, 'reasoning': False},
        )
        self.assertEqual(
            local_by_id['ollama/qwen2.5:14b']['capabilities'],
            {'tools': True, 'vision': False, 'fast': False, 'reasoning': False},
        )
        self.assertEqual(
            local_by_id['ollama/llama3.2:3b']['capabilities'],
            {'tools': True, 'vision': False, 'fast': False, 'reasoning': False},
        )
        self.assertEqual(
            local_by_id['ollama/deepseek-r1:8b']['capabilities'],
            {'tools': False, 'vision': False, 'fast': False, 'reasoning': True},
        )
        self.assertEqual(
            local_by_id['ollama/custom-fin:latest']['capabilities'],
            {'tools': True, 'vision': False, 'fast': True, 'reasoning': False},
        )
        self.assertEqual(
            local_by_id['ollama/unknown-model:1b']['capabilities'],
            {'tools': False, 'vision': False, 'fast': False, 'reasoning': False},
        )

    @patch.dict(
        os.environ,
        {'ENV_LOCAL_LLM_BASE_URL': 'http://localhost:1234', 'ENV_LOCAL_MODEL_OVERRIDES': ''},
        clear=False,
    )
    @patch('agents.model_catalog.urllib.request.urlopen')
    def test_falls_back_to_openai_v1_models_when_ollama_tags_fails(self, mock_urlopen):
        def side_effect(req, timeout=1.5):
            url = req.full_url if hasattr(req, 'full_url') else str(req)
            if url.endswith('/api/tags'):
                raise urllib.error.URLError('not ollama')
            return _fake_http_json_response(
                {'data': [{'id': 'llava-v1.6-mistral-7b'}, {'id': 'mistral-7b-instruct'}]}
            )

        mock_urlopen.side_effect = side_effect

        response = self.client.get('/api/models')
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data['local_runtime']['status'], 'online')
        self.assertIn(data['local_runtime']['engine'], ('vllm', 'lmstudio', 'openai'))

        local_by_id = {item['id']: item for item in data['local']}
        self.assertTrue(local_by_id['llava-v1.6-mistral-7b']['capabilities']['vision'])
        self.assertTrue(local_by_id['llava-v1.6-mistral-7b']['capabilities']['tools'])
        self.assertTrue(local_by_id['mistral-7b-instruct']['capabilities']['tools'])
        self.assertFalse(local_by_id['mistral-7b-instruct']['capabilities']['vision'])

    @patch.dict(
        os.environ,
        {'ENV_LOCAL_LLM_BASE_URL': 'http://localhost:11434'},
        clear=False,
    )
    @patch('agents.model_catalog.urllib.request.urlopen')
    def test_caches_local_probe_for_30s_and_bypasses_on_refresh_query_or_post(self, mock_urlopen):
        mock_urlopen.side_effect = [
            _fake_http_json_response({'models': [{'name': 'qwen2.5:14b'}]}),
            _fake_http_json_response({'models': [{'name': 'qwen2.5:14b'}, {'name': 'llama3.2:3b'}]}),
            _fake_http_json_response(
                {'models': [{'name': 'qwen2.5:14b'}, {'name': 'llama3.2:3b'}, {'name': 'deepseek-r1:8b'}]}
            ),
        ]

        first = self.client.get('/api/models')
        self.assertEqual(first.status_code, 200)
        self.assertEqual(len(first.json()['local']), 1)

        # Cached hit: should NOT call urlopen again
        second = self.client.get('/api/models')
        self.assertEqual(second.status_code, 200)
        self.assertEqual(len(second.json()['local']), 1)
        self.assertEqual(mock_urlopen.call_count, 1)

        # ?refresh=true bypasses cache
        third = self.client.get('/api/models?refresh=true')
        self.assertEqual(third.status_code, 200)
        self.assertEqual(len(third.json()['local']), 2)
        self.assertEqual(mock_urlopen.call_count, 2)

        # POST /api/models/refresh bypasses cache
        fourth = self.client.post('/api/models/refresh')
        self.assertEqual(fourth.status_code, 200)
        self.assertEqual(len(fourth.json()['local']), 3)
        self.assertEqual(mock_urlopen.call_count, 3)

    @patch.dict(
        os.environ,
        {'ENV_LOCAL_LLM_BASE_URL': 'http://localhost:11434'},
        clear=False,
    )
    @patch('agents.model_catalog.urllib.request.urlopen')
    def test_unreachable_local_runtime_still_returns_200_with_offline_status(self, mock_urlopen):
        mock_urlopen.side_effect = urllib.error.URLError('connection refused')

        response = self.client.get('/api/models')
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data['local'], [])
        self.assertEqual(data['local_runtime']['status'], 'offline')
        self.assertIsNone(data['local_runtime']['engine'])
        self.assertTrue(len(data['cloud']) > 0)

    @patch.dict(os.environ, {'GROQ_API_KEY': 'test-groq-key'}, clear=False)
    @patch('langchain_openai.ChatOpenAI')
    def test_create_chat_model_parameterizes_groq_model_id(self, mock_chat_openai):
        from agents.llm_factory import create_chat_model

        create_chat_model({'id': 'groq/llama-3.1-8b-instant', 'provider': 'Groq', 'tier': 'cloud'})
        self.assertEqual(mock_chat_openai.call_args.kwargs['model'], 'llama-3.1-8b-instant')

        create_chat_model({'id': 'groq-llama-3.3-70b', 'provider': 'Groq', 'tier': 'cloud'})
        self.assertEqual(mock_chat_openai.call_args.kwargs['model'], 'groq-llama-3.3-70b')
