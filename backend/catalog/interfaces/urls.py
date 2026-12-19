from django.urls import path

from catalog.interfaces.views import ModelsCatalogView, ModelsRefreshView

urlpatterns = [
    path('models', ModelsCatalogView.as_view(), name='models-catalog'),
    path('models/refresh', ModelsRefreshView.as_view(), name='models-refresh'),
]
