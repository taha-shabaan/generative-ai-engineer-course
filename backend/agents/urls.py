from django.urls import path

from agents.views import (
    AuthLogoutView,
    AuthMeView,
    AuthOAuthView,
    ChatView,
    HealthView,
    ModelsCatalogView,
    ModelsRefreshView,
    RagUploadView,
    SheetsWorkspaceView,
    ThreadDetailView,
    ThreadListCreateView,
    UploadView,
    VoiceTranscribeView,
)

urlpatterns = [
    path('health', HealthView.as_view(), name='health'),
    path('auth/me', AuthMeView.as_view(), name='auth-me'),
    path('auth/oauth', AuthOAuthView.as_view(), name='auth-oauth'),
    path('auth/logout', AuthLogoutView.as_view(), name='auth-logout'),
    path('chat', ChatView.as_view(), name='chat'),
    path('upload', UploadView.as_view(), name='upload'),
    path('voice/transcribe', VoiceTranscribeView.as_view(), name='voice-transcribe'),
    path('models', ModelsCatalogView.as_view(), name='models-catalog'),
    path('models/refresh', ModelsRefreshView.as_view(), name='models-refresh'),
    path('rag/upload', RagUploadView.as_view(), name='rag-upload'),
    path('sheets', SheetsWorkspaceView.as_view(), name='sheets-workspace'),
    path('threads', ThreadListCreateView.as_view(), name='threads-list-create'),
    path('threads/<uuid:thread_id>', ThreadDetailView.as_view(), name='threads-detail'),
]
