from unittest.mock import MagicMock, patch

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase, override_settings
from pydantic import ValidationError
from rest_framework.test import APITestCase


class S3SettingsValidationTests(SimpleTestCase):
    def test_s3_settings_validate_ttl_bounds_and_endpoint_scheme(self):
        from config.settings.schema import LocalBackendSettings

        cfg = LocalBackendSettings(
            ENV_S3_BUCKET='ai-hub-media-prod',
            ENV_S3_REGION='eu-west-1',
            ENV_S3_ENDPOINT_URL='https://s3.eu-west-1.amazonaws.com',
            SECRET_S3_ACCESS_KEY_ID='AKIAEXAMPLE',
            SECRET_S3_SECRET_ACCESS_KEY='secret-example',
            ENV_S3_PRESIGNED_TTL_SECONDS=900,
        )
        self.assertTrue(cfg.s3_is_configured)
        self.assertEqual(cfg.resolved_s3_access_key_id, 'AKIAEXAMPLE')
        self.assertEqual(cfg.resolved_s3_secret_access_key, 'secret-example')

        with self.assertRaises(ValidationError):
            LocalBackendSettings(ENV_S3_PRESIGNED_TTL_SECONDS=30)

        with self.assertRaises(ValidationError):
            LocalBackendSettings(ENV_S3_ENDPOINT_URL='ftp://invalid-endpoint')


class S3MediaStorageAdapterTests(SimpleTestCase):
    def test_s3_adapter_puts_presigns_and_deletes_canonical_keys(self):
        from agents.storage import S3MediaStorageAdapter, parse_s3_uri

        mock_client = MagicMock()
        mock_client.generate_presigned_url.return_value = (
            'https://ai-hub-media.s3.amazonaws.com/uploads/meal.png?X-Amz-Signature=abc'
        )
        mock_client.delete_objects.return_value = {'Deleted': [{'Key': 'uploads/meal.png'}]}

        adapter = S3MediaStorageAdapter(
            bucket='ai-hub-media',
            region='us-east-1',
            presigned_ttl_seconds=600,
            s3_client=mock_client,
        )

        uri = adapter.put_bytes(
            key='uploads/meal.png',
            data=b'png-bytes',
            content_type='image/png',
        )
        self.assertEqual(uri, 's3://ai-hub-media/uploads/meal.png')
        self.assertEqual(parse_s3_uri(uri), ('ai-hub-media', 'uploads/meal.png'))
        mock_client.put_object.assert_called_once_with(
            Bucket='ai-hub-media',
            Key='uploads/meal.png',
            Body=b'png-bytes',
            ContentType='image/png',
        )

        presigned = adapter.generate_presigned_url(uri)
        self.assertTrue(presigned.startswith('https://'))
        mock_client.generate_presigned_url.assert_called_once_with(
            'get_object',
            Params={'Bucket': 'ai-hub-media', 'Key': 'uploads/meal.png'},
            ExpiresIn=600,
        )

        deleted_count = adapter.delete_objects([uri])
        self.assertEqual(deleted_count, 1)
        mock_client.delete_objects.assert_called_once_with(
            Bucket='ai-hub-media',
            Delete={'Objects': [{'Key': 'uploads/meal.png'}]},
        )


_PNG_HEADER = b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x02\x00\x00\x00\x90wS\xde'


class UploadAndRagS3PersistenceTests(APITestCase):
    def test_upload_endpoint_stores_canonical_s3_key_in_db_and_returns_presigned_url(self):
        from agents.models import Attachment
        from agents.storage import S3MediaStorageAdapter

        mock_client = MagicMock()
        mock_client.generate_presigned_url.return_value = (
            'https://test-bucket.s3.amazonaws.com/hub/attachments/meal.png?X-Amz-Signature=sig1'
        )
        adapter = S3MediaStorageAdapter(bucket='test-bucket', s3_client=mock_client)

        uploaded = SimpleUploadedFile('meal.png', _PNG_HEADER, content_type='image/png')
        with patch('agents.storage.get_media_storage', return_value=adapter):
            response = self.client.post('/api/upload', {'file': uploaded}, format='multipart')

        self.assertEqual(response.status_code, 201)
        payload = response.json()
        self.assertEqual(
            payload['url'],
            'https://test-bucket.s3.amazonaws.com/hub/attachments/meal.png?X-Amz-Signature=sig1',
        )
        self.assertTrue(payload['s3_uri'].startswith('s3://test-bucket/'))
        self.assertIn('meal.png', payload['s3_key'])

        att = Attachment.objects.get(id=payload['id'])
        self.assertEqual(att.s3_key, payload['s3_key'])
        self.assertEqual(att.s3_uri, payload['s3_uri'])
        self.assertNotIn('X-Amz-Signature', att.s3_uri)
        mock_client.put_object.assert_called_once()

    def test_rag_upload_endpoint_stores_canonical_s3_key_in_db_and_returns_presigned_url(self):
        from agents.models import RagDocument
        from agents.storage import S3MediaStorageAdapter

        mock_client = MagicMock()
        mock_client.generate_presigned_url.return_value = (
            'https://test-bucket.s3.amazonaws.com/hub/rag/spec.pdf?X-Amz-Signature=sig2'
        )
        mock_client = MagicMock()
        mock_client.generate_presigned_url.return_value = (
            'https://test-bucket.s3.amazonaws.com/hub/rag/spec.pdf?X-Amz-Signature=sig2'
        )
        mock_body = MagicMock()
        mock_body.read.return_value = b'%PDF-1.4\n1 0 obj\n<<>>\nendobj\nHello RAG world\n%%EOF'
        mock_client.get_object.return_value = {'Body': mock_body}
        adapter = S3MediaStorageAdapter(bucket='test-bucket', s3_client=mock_client)

        pdf_file = SimpleUploadedFile(
            'spec.pdf',
            b'%PDF-1.4\n1 0 obj\n<<>>\nendobj\nHello RAG world\n%%EOF',
            content_type='application/pdf',
        )
        with patch('agents.storage.get_media_storage', return_value=adapter):
            response = self.client.post('/api/rag/upload', {'file': pdf_file}, format='multipart')

        self.assertEqual(response.status_code, 202)
        payload = response.json()['document']
        self.assertEqual(
            payload['url'],
            'https://test-bucket.s3.amazonaws.com/hub/rag/spec.pdf?X-Amz-Signature=sig2',
        )
        self.assertTrue(payload['s3_uri'].startswith('s3://test-bucket/'))
        doc = RagDocument.objects.get(id=payload['id'])
        self.assertEqual(doc.s3_key, payload['s3_key'])
        self.assertEqual(doc.s3_uri, payload['s3_uri'])
        self.assertNotIn('X-Amz-Signature', doc.s3_uri)
        mock_client.put_object.assert_called_once()


class ImageGenAndThreadLifecycleS3Tests(APITestCase):
    def test_image_gen_persists_canonical_s3_key_and_hydrates_presigned_url_on_thread_read(self):
        from agents.models import Thread, Turn
        from agents.storage import S3MediaStorageAdapter

        mock_client = MagicMock()
        mock_client.generate_presigned_url.side_effect = [
            'https://test-bucket.s3.amazonaws.com/hub/generated/img1.png?X-Amz-Signature=stream1',
            'https://test-bucket.s3.amazonaws.com/hub/generated/img1.png?X-Amz-Signature=stream2',
            'https://test-bucket.s3.amazonaws.com/hub/generated/img1.png?X-Amz-Signature=read3',
        ]
        adapter = S3MediaStorageAdapter(bucket='test-bucket', s3_client=mock_client)

        mock_gemini_resp = MagicMock()
        mock_gemini_resp.raise_for_status.return_value = None
        mock_gemini_resp.json.return_value = {
            'predictions': [{'bytesBase64Encoded': 'iVBORw0KGgo=', 'mimeType': 'image/png'}]
        }

        with (
            patch.dict('os.environ', {'GEMINI_API_KEY': 'test-gemini-key', 'IMAGE_PROVIDER': 'gemini'}, clear=False),
            patch('agents.storage.get_media_storage', return_value=adapter),
            patch('agents.multimodal.httpx.post', return_value=mock_gemini_resp),
        ):
            chat_resp = self.client.post(
                '/api/chat',
                {
                    'agent_id': 'image',
                    'model_id': 'gemini-2.5-flash',
                    'message': 'Sunset over Cairo',
                    'toggles': {'web_search': False, 'rag': False, 'voice_auto_speak': False},
                },
                format='json',
            )
            sse_body = b''.join(chat_resp.streaming_content).decode('utf-8')

        self.assertEqual(chat_resp.status_code, 200)
        self.assertIn('X-Amz-Signature=stream1', sse_body)
        mock_client.put_object.assert_called_once()

        thread = Thread.objects.first()
        self.assertIsNotNone(thread)
        assistant_turn = Turn.objects.filter(thread=thread, role=Turn.ROLE_ASSISTANT).first()
        self.assertIsNotNone(assistant_turn)
        self.assertEqual(len(assistant_turn.artifacts), 1)
        stored_artifact = assistant_turn.artifacts[0]
        self.assertTrue(stored_artifact['s3_uri'].startswith('s3://test-bucket/'))
        self.assertNotIn('url', stored_artifact)
        self.assertNotIn('X-Amz-Signature', str(stored_artifact))
        self.assertNotIn('data:image/png;base64,', str(stored_artifact))

        with patch('agents.storage.get_media_storage', return_value=adapter):
            read_resp = self.client.get(f'/api/threads/{thread.thread_id}')

        self.assertEqual(read_resp.status_code, 200)
        read_payload = read_resp.json()
        assistant_msg = [t for t in read_payload['turns'] if t['role'] == 'assistant'][0]
        hydrated_artifact = assistant_msg['artifacts'][0]
        self.assertEqual(
            hydrated_artifact['url'],
            'https://test-bucket.s3.amazonaws.com/hub/generated/img1.png?X-Amz-Signature=read3',
        )
        self.assertIn('X-Amz-Signature=read3', hydrated_artifact['content'])

        # Stored DB row remains unmutated
        assistant_turn.refresh_from_db()
        self.assertNotIn('url', assistant_turn.artifacts[0])

    def test_deleting_thread_deletes_associated_s3_attachments_and_generated_artifacts(self):
        from agents.models import Attachment, Thread, Turn
        from agents.storage import S3MediaStorageAdapter

        mock_client = MagicMock()
        mock_client.generate_presigned_url.return_value = (
            'https://test-bucket.s3.amazonaws.com/hub/attachments/meal.png?X-Amz-Signature=sig'
        )
        mock_client.delete_objects.return_value = {
            'Deleted': [
                {'Key': 'hub/attachments/meal.png'},
                {'Key': 'hub/generated/img1.png'},
            ]
        }
        adapter = S3MediaStorageAdapter(bucket='test-bucket', s3_client=mock_client)

        with patch('agents.storage.get_media_storage', return_value=adapter):
            upload_resp = self.client.post(
                '/api/upload',
                {'file': SimpleUploadedFile('meal.png', _PNG_HEADER, content_type='image/png')},
                format='multipart',
            )
            att_id = upload_resp.json()['id']

            thread_resp = self.client.post(
                '/api/threads',
                {'agent_id': 'food', 'title': 'Meal Log'},
                format='json',
            )
            thread_id = thread_resp.json()['id']

        thread = Thread.objects.get(thread_id=thread_id)
        Attachment.objects.filter(id=att_id).update(thread=thread)
        Turn.objects.create(
            thread=thread,
            role=Turn.ROLE_ASSISTANT,
            content='Generated image',
            artifacts=[
                {
                    'id': 'img_1',
                    'kind': 'preview',
                    'title': 'generated-image.html',
                    's3_key': 'hub/generated/img1.png',
                    's3_uri': 's3://test-bucket/hub/generated/img1.png',
                    'content': '',
                }
            ],
        )

        from agents.events.bus import use_eager_event_bus
        with (
            patch('agents.storage.get_media_storage', return_value=adapter),
            use_eager_event_bus(True),
        ):
            del_resp = self.client.delete(f'/api/threads/{thread_id}')

        self.assertEqual(del_resp.status_code, 204)
        self.assertFalse(Thread.objects.filter(thread_id=thread_id).exists())
        self.assertFalse(Attachment.objects.filter(id=att_id).exists())
        mock_client.delete_objects.assert_called_once()
        deleted_keys = [
            obj['Key'] for obj in mock_client.delete_objects.call_args.kwargs['Delete']['Objects']
        ]
        self.assertIn('hub/generated/img1.png', deleted_keys)
        self.assertTrue(any('meal.png' in k for k in deleted_keys))

    def test_deleting_thread_deletes_linked_rag_documents_and_s3_objects_and_uses_store_helper(self):
        from agents import multimodal
        from agents.models import RagDocument, Thread
        from agents.storage import S3MediaStorageAdapter

        mock_client = MagicMock()
        mock_client.generate_presigned_url.return_value = (
            'https://test-bucket.s3.amazonaws.com/hub/rag/spec.pdf?X-Amz-Signature=sig_rag'
        )
        mock_client.delete_objects.return_value = {'Deleted': [{'Key': 'hub/rag/spec.pdf'}]}
        mock_body = MagicMock()
        mock_body.read.return_value = b'%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\n%%EOF\n'
        mock_client.get_object.return_value = {'Body': mock_body}
        adapter = S3MediaStorageAdapter(bucket='test-bucket', s3_client=mock_client)

        pdf_bytes = b'%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\n%%EOF\n'
        with patch('agents.storage.get_media_storage', return_value=adapter):
            rag_resp = self.client.post(
                '/api/rag/upload',
                {'file': SimpleUploadedFile('spec.pdf', pdf_bytes, content_type='application/pdf')},
                format='multipart',
            )
            self.assertEqual(rag_resp.status_code, 202)
            rag_id = rag_resp.json()['document']['id']

            thread_resp = self.client.post(
                '/api/threads',
                {'agent_id': 'general', 'title': 'RAG Thread'},
                format='json',
            )
            thread_id = thread_resp.json()['id']

        thread = Thread.objects.get(thread_id=thread_id)
        RagDocument.objects.filter(id=rag_id).update(thread=thread)

        # Verify public multimodal.store_rag_document helper exists
        self.assertTrue(callable(getattr(multimodal, 'store_rag_document', None)))

        from agents.events.bus import use_eager_event_bus
        with (
            patch('agents.storage.get_media_storage', return_value=adapter),
            use_eager_event_bus(True),
        ):
            del_resp = self.client.delete(f'/api/threads/{thread_id}')

        self.assertEqual(del_resp.status_code, 204)
        self.assertFalse(Thread.objects.filter(thread_id=thread_id).exists())
        self.assertFalse(RagDocument.objects.filter(id=rag_id).exists())
        mock_client.delete_objects.assert_called_once()
        deleted_keys = [
            obj['Key'] for obj in mock_client.delete_objects.call_args.kwargs['Delete']['Objects']
        ]
        self.assertTrue(any('spec.pdf' in k for k in deleted_keys))


