import json
from unittest.mock import MagicMock, patch

from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework.test import APITestCase

from agents.models import HubUser, Thread, Turn

_PNG_HEADER = b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x02\x00\x00\x00\x90wS\xde'


class ImageUploadEndpointTests(APITestCase):
    def test_upload_image_returns_attachment_metadata_and_data_url(self):
        uploaded = SimpleUploadedFile('meal.png', _PNG_HEADER, content_type='image/png')

        response = self.client.post('/api/upload', {'file': uploaded}, format='multipart')

        self.assertEqual(response.status_code, 201)
        payload = response.json()
        self.assertTrue(payload['id'].startswith('att_'))
        self.assertEqual(payload['filename'], 'meal.png')
        self.assertEqual(payload['mime_type'], 'image/png')
        self.assertEqual(payload['size_bytes'], len(_PNG_HEADER))
        self.assertTrue(payload['url'].startswith('data:image/png;base64,'))

    def test_upload_rejects_missing_or_non_image_file(self):
        missing_resp = self.client.post('/api/upload', {}, format='multipart')
        self.assertEqual(missing_resp.status_code, 400)
        self.assertEqual(missing_resp.json()['code'], 'INVALID_UPLOAD')

        text_file = SimpleUploadedFile('notes.txt', b'hello world', content_type='text/plain')
        invalid_resp = self.client.post('/api/upload', {'file': text_file}, format='multipart')
        self.assertEqual(invalid_resp.status_code, 400)
        self.assertEqual(invalid_resp.json()['code'], 'INVALID_UPLOAD')


class VoiceTranscribeEndpointTests(APITestCase):
    def test_transcribe_audio_returns_transcript_from_stt_provider(self):
        audio_file = SimpleUploadedFile(
            'voice-input.webm',
            b'RIFF\x00\x00\x00\x00WAVEfmt ',
            content_type='audio/webm',
        )
        mock_response = MagicMock()
        mock_response.raise_for_status.return_value = None
        mock_response.json.return_value = {
            'text': 'Check the weather in Cairo today',
            'language': 'en',
        }

        with (
            patch.dict('os.environ', {'GROQ_API_KEY': 'test-groq-key'}, clear=False),
            patch('agents.multimodal.httpx.post', return_value=mock_response) as mock_post,
        ):
            response = self.client.post(
                '/api/voice/transcribe',
                {'audio': audio_file},
                format='multipart',
            )

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload['transcript'], 'Check the weather in Cairo today')
        self.assertEqual(payload['language'], 'en')
        mock_post.assert_called_once()

    def test_transcribe_rejects_missing_or_empty_audio(self):
        missing_resp = self.client.post('/api/voice/transcribe', {}, format='multipart')
        self.assertEqual(missing_resp.status_code, 400)
        self.assertEqual(missing_resp.json()['code'], 'INVALID_AUDIO')

        empty_audio = SimpleUploadedFile('empty.webm', b'', content_type='audio/webm')
        empty_resp = self.client.post(
            '/api/voice/transcribe',
            {'audio': empty_audio},
            format='multipart',
        )
        self.assertEqual(empty_resp.status_code, 400)
        self.assertEqual(empty_resp.json()['code'], 'INVALID_AUDIO')


class ChatMultimodalInputsTests(APITestCase):
    def test_chat_forwards_location_and_uploaded_image_attachment_to_llm(self):
        uploaded = SimpleUploadedFile('dish.png', _PNG_HEADER, content_type='image/png')
        upload_resp = self.client.post('/api/upload', {'file': uploaded}, format='multipart')
        self.assertEqual(upload_resp.status_code, 201)
        att_id = upload_resp.json()['id']

        captured_messages = []

        class FakeLlm:
            def stream(self, messages):
                captured_messages.extend(messages)
                yield MagicMock(content='Estimated 520 kcal.')

        with patch('agents.llm_factory.create_chat_model', return_value=FakeLlm()):
            response = self.client.post(
                '/api/chat',
                data=json.dumps(
                    {
                        'agent_id': 'food',
                        'model_id': 'gemini-2.5-flash',
                        'message': 'Analyze this meal',
                        'toggles': {'web_search': False, 'rag': False, 'voice_auto_speak': False},
                        'attachment_ids': [att_id],
                        'location': {'latitude': 30.0444, 'longitude': 31.2357},
                    }
                ),
                content_type='application/json',
            )
            body = b''.join(response.streaming_content).decode('utf-8')

        self.assertEqual(response.status_code, 200)
        self.assertIn('Estimated 520 kcal.', body)
        self.assertIn('30.0444, 31.2357', captured_messages[0].content)
        last_human = captured_messages[-1]
        self.assertIsInstance(last_human.content, list)
        self.assertEqual(last_human.content[0]['text'], 'Analyze this meal')
        self.assertEqual(last_human.content[1]['type'], 'image_url')
        self.assertTrue(last_human.content[1]['image_url']['url'].startswith('data:image/png;base64,'))

    def test_chat_rejects_image_attachment_with_non_vision_model_before_run_or_quota(self):
        uploaded = SimpleUploadedFile('diagram.png', _PNG_HEADER, content_type='image/png')
        upload_resp = self.client.post('/api/upload', {'file': uploaded}, format='multipart')
        self.assertEqual(upload_resp.status_code, 201)
        att_id = upload_resp.json()['id']

        with patch.dict(
            'os.environ',
            {'GEMINI_API_KEY': 'test-gemini-key', 'GROQ_API_KEY': 'test-groq-key'},
            clear=False,
        ):
            response = self.client.post(
                '/api/chat',
                data=json.dumps(
                    {
                        'agent_id': 'coding',
                        'model_id': 'groq-llama-3.3-70b',
                        'message': 'Explain this architecture diagram',
                        'toggles': {'web_search': False, 'rag': False, 'voice_auto_speak': False},
                        'attachment_ids': [att_id],
                    }
                ),
                content_type='application/json',
            )

        self.assertEqual(response.status_code, 400)
        data = response.json()
        self.assertEqual(data['code'], 'CAPABILITY_MISMATCH')
        self.assertEqual(data['suggested_fallback_model_id'], 'gemini-2.5-flash')
        self.assertEqual(Thread.objects.count(), 0)
        self.assertEqual(Turn.objects.count(), 0)
        self.assertEqual(HubUser.objects.filter(turns_used_24h__gt=0).count(), 0)


class ImageGenerationProviderTests(APITestCase):
    def test_generate_image_invokes_openai_when_configured(self):
        from agents import multimodal

        mock_response = MagicMock()
        mock_response.raise_for_status.return_value = None
        mock_response.json.return_value = {
            'data': [{'url': 'https://example.com/dalle-render.png'}]
        }

        with (
            patch.dict('os.environ', {'OPENAI_API_KEY': 'test-openai-key', 'IMAGE_PROVIDER': 'openai'}, clear=False),
            patch('agents.multimodal.httpx.post', return_value=mock_response) as mock_post,
        ):
            result = multimodal.generate_image_for_prompt('Espresso machine on travertine')

        mock_post.assert_called_once()
        self.assertIn('api.openai.com/v1/images/generations', mock_post.call_args[0][0])
        self.assertEqual(result['provider'], 'openai')
        self.assertEqual(result['model'], 'dall-e-3')
        self.assertIn('https://example.com/dalle-render.png', result['artifact']['content'])

    def test_generate_image_invokes_gemini_when_configured(self):
        from agents import multimodal

        mock_response = MagicMock()
        mock_response.raise_for_status.return_value = None
        mock_response.json.return_value = {
            'predictions': [{'bytesBase64Encoded': 'iVBORw0KGgo=', 'mimeType': 'image/png'}]
        }

        with (
            patch.dict('os.environ', {'GEMINI_API_KEY': 'test-gemini-key', 'IMAGE_PROVIDER': 'gemini'}, clear=False),
            patch('agents.multimodal.httpx.post', return_value=mock_response) as mock_post,
        ):
            result = multimodal.generate_image_for_prompt('Sunset over desert')

        mock_post.assert_called_once()
        self.assertIn('generativelanguage.googleapis.com', mock_post.call_args[0][0])
        self.assertEqual(result['provider'], 'google')
        self.assertEqual(result['model'], 'imagen-3.0-generate-002')
        self.assertIn('data:image/png;base64,iVBORw0KGgo=', result['artifact']['content'])
