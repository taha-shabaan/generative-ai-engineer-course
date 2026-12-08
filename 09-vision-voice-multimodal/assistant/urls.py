# assistant/urls.py
from django.urls import path

from assistant.views import (
    ActiveThreadView,
    ImageGenerateView,
    ResetThreadView,
    VisionAnalyzeView,
    VoiceAskView,
    workspace_view,
)

urlpatterns = [
    path("", workspace_view, name="workspace"),
    path("api/v1/thread/", ActiveThreadView.as_view(), name="api-active-thread"),
    path("api/v1/thread/reset/", ResetThreadView.as_view(), name="api-reset-thread"),
    path("api/v1/vision/", VisionAnalyzeView.as_view(), name="api-vision"),
    path("api/v1/generate-image/", ImageGenerateView.as_view(), name="api-generate-image"),
    path("api/v1/voice/", VoiceAskView.as_view(), name="api-voice"),
]
