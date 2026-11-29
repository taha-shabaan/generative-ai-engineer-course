from django.urls import path

from agents.views import (
    AuthLogoutView,
    AuthMeView,
    AuthOAuthView,
    ThreadDetailView,
    ThreadListCreateView,
)

urlpatterns = [
    path('auth/me', AuthMeView.as_view(), name='auth-me'),
    path('auth/oauth', AuthOAuthView.as_view(), name='auth-oauth'),
    path('auth/logout', AuthLogoutView.as_view(), name='auth-logout'),
    path('threads', ThreadListCreateView.as_view(), name='threads-list-create'),
    path('threads/<uuid:thread_id>', ThreadDetailView.as_view(), name='threads-detail'),
]
