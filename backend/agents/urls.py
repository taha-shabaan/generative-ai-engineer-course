from django.urls import path

from agents.views import AuthMeView

urlpatterns = [
    path('auth/me', AuthMeView.as_view(), name='auth-me'),
]
