"""Thin DRF stub views for `catalog` — keeps the frontend model picker working."""

from datetime import datetime, timezone

from rest_framework import status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView


def _sample_catalog() -> dict[str, object]:
    now = datetime.now(timezone.utc).isoformat()
    return {
        "cloud": [
            {
                "id": "gemini-2.5-flash",
                "name": "Gemini 2.5 Flash (Sample)",
                "provider": "google",
                "tier": "cloud",
                "runtime": "cloud",
                "available": True,
                "capabilities": {
                    "vision": True,
                    "voice": True,
                    "tools": True,
                    "image_gen": False,
                    "rag": True,
                    "web_search": True,
                },
                "context_window": "1M tokens",
                "badge": "Sample",
            }
        ],
        "local": [],
        "local_runtime": {
            "status": "offline",
            "engine": "ollama",
            "cached_at": now,
        },
    }


class ModelsCatalogView(APIView):
    def get(self, request: Request) -> Response:
        # TODO: Replace with `catalog.application.use_cases.ListModelsUseCase`.
        return Response(_sample_catalog(), status=status.HTTP_200_OK)


class ModelsRefreshView(APIView):
    def post(self, request: Request) -> Response:
        # TODO: Replace with `catalog.application.use_cases.RefreshLocalModelsUseCase`.
        return Response(_sample_catalog(), status=status.HTTP_200_OK)
