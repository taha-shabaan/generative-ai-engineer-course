from django.urls import path

from workspace.interfaces.views import RagUploadView, SheetsWorkspaceView

urlpatterns = [
    path('rag/upload', RagUploadView.as_view(), name='rag-upload'),
    path('sheets', SheetsWorkspaceView.as_view(), name='sheets-workspace'),
]
