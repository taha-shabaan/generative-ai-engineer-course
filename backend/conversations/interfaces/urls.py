from django.urls import path

from conversations.interfaces.views import (
    ChatView,
    ThreadDetailView,
    ThreadListCreateView,
    UploadView,
    VoiceTranscribeView,
)

urlpatterns = [
    path('chat', ChatView.as_view(), name='chat'),
    path('upload', UploadView.as_view(), name='upload'),
    path('voice/transcribe', VoiceTranscribeView.as_view(), name='voice-transcribe'),
    path('threads', ThreadListCreateView.as_view(), name='threads-list-create'),
    path('threads/<uuid:thread_id>', ThreadDetailView.as_view(), name='threads-detail'),
]
