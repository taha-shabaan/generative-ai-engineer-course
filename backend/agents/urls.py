from django.urls import path

from agents.views import (
    AuthLogoutView,
    AuthMeView,
    AuthOAuthView,
    ChatView,
    ModelsCatalogView,
    ModelsRefreshView,
    ThreadDetailView,
    ThreadListCreateView,
)

urlpatterns = [
    path('auth/me', AuthMeView.as_view(), name='auth-me'),
    path('auth/oauth', AuthOAuthView.as_view(), name='auth-oauth'),
    path('auth/logout', AuthLogoutView.as_view(), name='auth-logout'),
    path('chat', ChatView.as_view(), name='chat'),
    path('models', ModelsCatalogView.as_view(), name='models-catalog'),
    path('models/refresh', ModelsRefreshView.as_view(), name='models-refresh'),
    path('threads', ThreadListCreateView.as_view(), name='threads-list-create'),
    path('threads/<uuid:thread_id>', ThreadDetailView.as_view(), name='threads-detail'),
]
