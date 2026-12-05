import json
from unittest.mock import patch

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase


class WorkspaceEndpointsTests(TestCase):
    def test_sheets_workspace_get_returns_demo_sandbox_and_put_persists_rows(self):
        get_resp = self.client.get('/api/sheets')
        self.assertEqual(get_resp.status_code, 200)
        payload = get_resp.json()
        self.assertEqual(payload['mode'], 'sandbox')
        self.assertEqual(payload['sheet_name'], 'Q4_AI_Hub_Tracker')
        self.assertIsInstance(payload['rows'], list)
        self.assertGreater(len(payload['rows']), 0)

        updated_rows = [
            {
                'id': 1,
                'service': 'Gemini 2.5 Flash',
                'category': 'Cloud LLM',
                'monthly': '$18',
                'status': 'Active',
            },
            {
                'id': 2,
                'service': 'Supabase Postgres',
                'category': 'Database',
                'monthly': '$25',
                'status': 'Review',
            },
        ]
        put_resp = self.client.put(
            '/api/sheets',
            data=json.dumps({'sheet_name': 'Q4_AI_Hub_Tracker', 'rows': updated_rows}),
            content_type='application/json',
        )
        self.assertEqual(put_resp.status_code, 200)
        self.assertEqual(put_resp.json()['rows'], updated_rows)

        # Verify persistence for the same visitor cookie
        get_again = self.client.get('/api/sheets')
        self.assertEqual(get_again.status_code, 200)
        self.assertEqual(get_again.json()['rows'], updated_rows)

    def test_rag_upload_validates_pdf_and_chat_receives_attachment_ids(self):
        missing_resp = self.client.post('/api/rag/upload')
        self.assertEqual(missing_resp.status_code, 400)

        pdf_bytes = b'%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\ntrailer\n<< /Root 1 0 R >>\n%%EOF\n'
        pdf_file = SimpleUploadedFile('architecture.pdf', pdf_bytes, content_type='application/pdf')
        upload_resp = self.client.post('/api/rag/upload', {'file': pdf_file})
        self.assertEqual(upload_resp.status_code, 202)
        upload_data = upload_resp.json()
        doc_payload = self.client.get(upload_data['poll_url']).json()['result']
        self.assertEqual(doc_payload['name'], 'architecture.pdf')
        self.assertEqual(doc_payload['status'], 'ready')
        self.assertGreaterEqual(doc_payload['pages'], 1)
        self.assertGreaterEqual(doc_payload['chunks'], 1)
        self.assertTrue(doc_payload['rag_document_id'])

        captured_kwargs = {}

        def fake_stream(**kwargs):
            captured_kwargs.update(kwargs)
            yield {'type': 'token.delta', 'delta': 'Grounded answer'}

        with patch('agents.views.stream_chat_completion', side_effect=fake_stream):
            chat_resp = self.client.post(
                '/api/chat',
                data=json.dumps(
                    {
                        'agent_id': 'general',
                        'model_id': 'gemini-2.5-flash',
                        'message': 'Summarize the uploaded PDF',
                        'toggles': {'web_search': False, 'rag': True, 'voice_auto_speak': False},
                        'attachment_ids': [doc_payload['rag_document_id']],
                    }
                ),
                content_type='application/json',
            )
            self.assertEqual(chat_resp.status_code, 200)
            b''.join(chat_resp.streaming_content)

        self.assertEqual(captured_kwargs.get('attachment_ids'), [doc_payload['rag_document_id']])

    def test_rag_upload_defaults_to_pgvector_and_retrieves_extracted_chunks(self):
        from agents.capabilities import retrieve_rag_context
        from agents.models import RagDocument

        pdf_bytes = (
            b'%PDF-1.4\n'
            b'Pgvector hybrid retrieval reduces query latency by 40 percent in production.\n'
            b'%%EOF\n'
        )
        pdf_file = SimpleUploadedFile('rag-notes.pdf', pdf_bytes, content_type='application/pdf')
        upload_resp = self.client.post('/api/rag/upload', {'file': pdf_file})
        self.assertEqual(upload_resp.status_code, 202)
        doc_id = upload_resp.json()['document']['id']

        doc = RagDocument.objects.get(id=doc_id)
        self.assertEqual(doc.vector_store, 'pgvector')

        chunks = retrieve_rag_context('hybrid retrieval latency', attachment_ids=[doc_id])
        self.assertGreater(len(chunks), 0)
        self.assertEqual(chunks[0]['source'], 'rag-notes.pdf')
        self.assertIn('Pgvector hybrid retrieval', chunks[0]['content'])
