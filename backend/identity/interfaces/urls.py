from django.urls import path

from identity.interfaces.views import AuthLogoutView, AuthMeView, AuthOAuthView

urlpatterns = [
    path('auth/me', AuthMeView.as_view(), name='auth-me'),
    path('auth/oauth', AuthOAuthView.as_view(), name='auth-oauth'),
    path('auth/logout', AuthLogoutView.as_view(), name='auth-logout'),
]
