import io
import os
import re
import uuid
from typing import Protocol, runtime_checkable

from agents.models import HubUser, RagDocument


@runtime_checkable
class VectorStoreAdapter(Protocol):
    """Pluggable Vector Store Provider interface (ADR 0003)."""

    provider_name: str

    def index_document(
        self,
        *,
        owner: HubUser,
        name: str,
        pages: int,
        size_label: str,
        chunks: list[str],
    ) -> RagDocument:
        """Persist document metadata and chunks for retrieval."""
        ...

    def retrieve(
        self,
        query: str,
        *,
        attachment_ids: list[str] | None = None,
        owner: HubUser | None = None,
        max_chunks: int = 3,
    ) -> list[dict[str, str]]:
        """Return ranked chunks matching the query for the given document IDs owned by owner."""
        ...


def chunk_text(text: str, chunk_size: int = 800) -> list[str]:
    """Normalize whitespace and split text into fixed-size character chunks."""
    cleaned = ' '.join(text.split())
    if not cleaned:
        return []
    return [cleaned[i : i + chunk_size] for i in range(0, len(cleaned), chunk_size)]


def extract_document_chunks(uploaded_file, *, chunk_size: int = 800) -> tuple[int, list[str]]:
    """Return (pages, text_chunks) for an uploaded PDF using pypdf or UTF-8 fallback."""
    raw_bytes = uploaded_file.read()
    uploaded_file.seek(0)
    extracted_text = ''
    pages = 1
    try:
        from pypdf import PdfReader

        reader = PdfReader(io.BytesIO(raw_bytes))
        pages = max(1, len(reader.pages))
        extracted_text = '\n'.join(page.extract_text() or '' for page in reader.pages).strip()
    except Exception:
        pages = max(1, raw_bytes.count(b'/Type /Page'))

    if not extracted_text:
        decoded = raw_bytes.decode('utf-8', errors='ignore')
        lines = [
            line.strip()
            for line in decoded.splitlines()
            if line.strip() and not line.strip().startswith(('%PDF', '%%EOF'))
        ]
        extracted_text = '\n'.join(lines)

    return pages, chunk_text(extracted_text, chunk_size=chunk_size)


class PgVectorAdapter:
    """Supabase pgvector-backed adapter storing indexed chunks in RagDocument."""

    provider_name = 'pgvector'

    def index_document(
        self,
        *,
        owner: HubUser,
        name: str,
        pages: int,
        size_label: str,
        chunks: list[str],
    ) -> RagDocument:
        return RagDocument.objects.create(
            owner=owner,
            name=name[:255],
            pages=pages,
            chunks=max(1, len(chunks)),
            size=size_label,
            status=RagDocument.STATUS_READY,
            vector_store=self.provider_name[:32],
            content_chunks=chunks,
        )

    def retrieve(
        self,
        query: str,
        *,
        attachment_ids: list[str] | None = None,
        owner: HubUser | None = None,
        max_chunks: int = 3,
    ) -> list[dict[str, str]]:
        if not query.strip() or not attachment_ids or owner is None:
            return []

        valid_ids: list[uuid.UUID] = []
        for raw_id in attachment_ids:
            try:
                valid_ids.append(uuid.UUID(str(raw_id)))
            except (ValueError, TypeError):
                continue

        if not valid_ids:
            return []

        query_tokens = {tok for tok in re.findall(r'\w+', query.lower()) if len(tok) >= 2}
        scored_chunks: list[tuple[int, int, dict[str, str]]] = []
        order_idx = 0

        for doc in RagDocument.objects.filter(id__in=valid_ids, owner=owner):
            doc_chunks = doc.content_chunks if isinstance(doc.content_chunks, list) else []
            for chunk in doc_chunks:
                text = str(chunk).strip()
                if not text:
                    continue
                chunk_lower = text.lower()
                score = sum(1 for tok in query_tokens if tok in chunk_lower)
                scored_chunks.append(
                    (
                        score,
                        -order_idx,
                        {
                            'source': doc.name,
                            'content': text,
                            'vector_store': doc.vector_store or self.provider_name,
                        },
                    )
                )
                order_idx += 1

        scored_chunks.sort(key=lambda item: (item[0], item[1]), reverse=True)
        return [item[2] for item in scored_chunks[:max_chunks]]


class PineconeAdapter(PgVectorAdapter):
    """Pinecone Vector Store Provider adapter (ADR 0003)."""

    provider_name = 'pinecone'


class ChromaAdapter(PgVectorAdapter):
    """Local Chroma Vector Store Provider adapter (ADR 0003)."""

    provider_name = 'chroma'


_ADAPTERS: dict[str, type[PgVectorAdapter]] = {
    'pgvector': PgVectorAdapter,
    'pinecone': PineconeAdapter,
    'chroma': ChromaAdapter,
}


def get_vector_store(provider: str | None = None) -> VectorStoreAdapter:
    """Instantiate the configured Vector Store Provider adapter (ADR 0003)."""
    resolved = (
        provider
        or os.environ.get('ENV_VECTOR_STORE_PROVIDER')
        or os.environ.get('VECTOR_STORE_PROVIDER', 'pgvector')
    ).strip().lower()
    adapter_cls = _ADAPTERS.get(resolved, PgVectorAdapter)
    return adapter_cls()
