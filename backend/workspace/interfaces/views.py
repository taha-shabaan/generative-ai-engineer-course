"""Thin DRF stub views for `workspace` (RAG & Sheets) — keeps the frontend working."""

from datetime import datetime, timezone
import uuid

from rest_framework import status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

_SAMPLE_ROWS: list[dict[str, object]] = [
    {"id": "row-1", "task": "Build domain entities", "status": "todo"},
    {"id": "row-2", "task": "Implement repository adapter", "status": "todo"},
]


class RagUploadView(APIView):
    def post(self, request: Request) -> Response:
        # TODO: Replace with `workspace.application.use_cases.IndexRagDocumentUseCase`.
        uploaded = request.FILES.get("file")
        name = uploaded.name if uploaded else "sample.pdf"
        size_kb = f"{max(1, (uploaded.size if uploaded else 1024) // 1024)} KB"
        return Response(
            {
                "id": str(uuid.uuid4()),
                "name": name,
                "pages": 1,
                "chunks": 1,
                "size": size_kb,
                "status": "ready",
            },
            status=status.HTTP_201_CREATED,
        )


class SheetsWorkspaceView(APIView):
    def get(self, request: Request) -> Response:
        # TODO: Replace with `workspace.application.use_cases.GetSheetWorkspaceUseCase`.
        return Response(
            {
                "sheet_name": "Sample DDD Sheet",
                "mode": "sandbox",
                "rows": _SAMPLE_ROWS,
                "updated_at": datetime.now(timezone.utc).isoformat(),
            },
            status=status.HTTP_200_OK,
        )

    def put(self, request: Request) -> Response:
        # TODO: Replace with `workspace.application.use_cases.SaveSheetWorkspaceUseCase`.
        rows = request.data.get("rows", _SAMPLE_ROWS)
        sheet_name = request.data.get("sheet_name", "Sample DDD Sheet")
        return Response(
            {
                "sheet_name": sheet_name,
                "mode": "sandbox",
                "rows": rows,
                "updated_at": datetime.now(timezone.utc).isoformat(),
            },
            status=status.HTTP_200_OK,
        )
