from django.urls import path

from agents.views import AuthMeView, ThreadDetailView, ThreadListCreateView

urlpatterns = [
    path('auth/me', AuthMeView.as_view(), name='auth-me'),
    path('threads', ThreadListCreateView.as_view(), name='threads-list-create'),
    path('threads/<uuid:thread_id>', ThreadDetailView.as_view(), name='threads-detail'),
]
