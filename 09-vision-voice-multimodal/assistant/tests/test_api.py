# assistant/tests/test_api.py
from unittest.mock import patch

from django.core.cache import cache
from django.test import override_settings
from rest_framework import status
from rest_framework.test import APIClient, APITestCase

from assistant.exceptions import AIServiceError
from assistant.models import ConversationThread


class AssistantAPITests(APITestCase):
    def setUp(self) -> None:
        cache.clear()

    def test_guest_session_creates_and_isolates_threads(self) -> None:
        client_a = APIClient()
        client_b = APIClient()

        res_a = client_a.get("/api/v1/thread/")
        self.assertEqual(res_a.status_code, status.HTTP_200_OK)
        thread_a_id = res_a.json()["thread"]["id"]

        # Visitor B tries to pass Visitor A's thread_id -> must NOT get Visitor A's thread
        res_b = client_b.get(f"/api/v1/thread/?thread_id={thread_a_id}")
        self.assertEqual(res_b.status_code, status.HTTP_200_OK)
        self.assertNotEqual(res_b.json()["thread"]["id"], thread_a_id)
        self.assertEqual(ConversationThread.objects.count(), 2)

    def test_vision_endpoint_returns_400_when_no_image_provided(self) -> None:
        res = self.client.post("/api/v1/vision/", {"prompt": "What is this?"})
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(res.json()["error"]["code"], "MEDIA_VALIDATION_ERROR")

    @override_settings(DAILY_IMAGE_GEN_LIMIT=1)
    @patch("assistant.views.process_image_generation_turn")
    def test_image_generation_enforces_daily_quota_with_429(self, mock_service) -> None:
        mock_service.side_effect = AIServiceError("Simulated upstream error")

        # 1st call consumes the 1 daily slot (and maps AIServiceError -> 503)
        res1 = self.client.post("/api/v1/generate-image/", {"prompt": "A desert sunset"})
        self.assertEqual(res1.status_code, status.HTTP_503_SERVICE_UNAVAILABLE)

        # 2nd call hits the daily limit -> 429 Too Many Requests
        res2 = self.client.post("/api/v1/generate-image/", {"prompt": "Another sunset"})
        self.assertEqual(res2.status_code, status.HTTP_429_TOO_MANY_REQUESTS)
        self.assertEqual(res2.json()["error"]["code"], "QUOTA_EXCEEDED")

    def test_voice_endpoint_returns_400_without_audio_file(self) -> None:
        res = self.client.post("/api/v1/voice/", {})
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(res.json()["error"]["code"], "MEDIA_VALIDATION_ERROR")
