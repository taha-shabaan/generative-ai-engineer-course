from django.urls import path

from agents.views import AuthMeView, ModelsCatalogView, ModelsRefreshView

urlpatterns = [
    path('auth/me', AuthMeView.as_view(), name='auth-me'),
    path('models', ModelsCatalogView.as_view(), name='models-catalog'),
    path('models/refresh', ModelsRefreshView.as_view(), name='models-refresh'),
]
