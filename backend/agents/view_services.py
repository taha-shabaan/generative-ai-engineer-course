"""Domain service helpers extracted from HTTP views to keep Django views thin."""

from __future__ import annotations

from typing import Any

from django.db import transaction

from agents import multimodal, storage as media_storage
from agents.budget import (
    BudgetExceededError,
    build_budget_exceeded_payload,
    check_and_reserve_budget,
    find_ollama_fallback,
    settle_budget_spend,
)
from agents.model_catalog import get_models_catalog
from agents.models import Attachment, HubUser, RagDocument, Run, Thread, WorkspaceSheet, purge_langgraph_checkpoints
from agents.queries.thread_summary import delete_thread_summary
from agents.observability import get_logger
from agents.tasks import process_rag_document_task, send_bulk_email_report_task
from agents.vector_store import get_vector_store
from agents.workspace_oauth import get_workspace_status, resolve_workspace_access_token
from ai_engine.workspace import (
    default_workspace_http_request,
    read_google_sheet,
    write_google_sheet_rows,
)

_logger = get_logger('agents.view_services')

DEFAULT_SANDBOX_SHEET_ROWS: list[dict[str, Any]] = [
    {
        'id': 1,
        'service': 'Gemini 2.5 Flash',
        'category': 'Cloud LLM',
        'monthly': '$12',
        'status': 'Active',
    },
    {
        'id': 2,
        'service': 'Ollama Local (qwen2.5)',
        'category': 'Local LLM',
        'monthly': '$0',
        'status': 'Active',
    },
    {
        'id': 3,
        'service': 'Supabase Postgres',
        'category': 'Database',
        'monthly': '$0',
        'status': 'Active',
    },
]


def delete_thread_with_media(thread: Thread) -> None:
    """Delete a Thread, its linked media/RAG records, LangGraph checkpoints, and S3 objects."""
    tid = str(thread.thread_id)
    attachments = list(Attachment.objects.filter(thread=thread))
    rag_documents = list(RagDocument.objects.filter(thread=thread))
    turns = list(thread.turns.all())
    s3_targets = media_storage.collect_s3_targets(
        attachments=attachments,
        rag_documents=rag_documents,
        turns=turns,
    )

    with transaction.atomic():
        Attachment.objects.filter(thread=thread).delete()
        RagDocument.objects.filter(thread=thread).delete()
        thread.delete()
        delete_thread_summary(tid)
        purge_langgraph_checkpoints([tid])

    if s3_targets:
        media_storage.get_media_storage().delete_objects(s3_targets)


def transcribe_and_store_voice(
    *,
    hub_user: HubUser,
    raw_bytes: bytes,
    filename: str,
    mime_type: str,
) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    """Reserve budget, transcribe voice audio, settle spend, and persist audio Attachment."""
    try:
        reserved_usd = check_and_reserve_budget(user_id=str(hub_user.id))
    except BudgetExceededError as exc:
        ollama_fallback = find_ollama_fallback(get_models_catalog())
        return None, build_budget_exceeded_payload(
            exc,
            suggested_fallback_model_id=ollama_fallback,
        )

    try:
        result = multimodal.transcribe_audio(
            audio_bytes=raw_bytes,
            filename=filename,
            mime_type=mime_type,
        )
        settle_budget_spend(
            user_id=str(hub_user.id),
            reserved_usd=reserved_usd,
            actual_usd=result.get('cost_usd', reserved_usd),
        )
    except multimodal.SttUnavailableError as exc:
        settle_budget_spend(user_id=str(hub_user.id), reserved_usd=reserved_usd, actual_usd=0)
        return None, {
            'code': 'STT_UNAVAILABLE',
            'message': str(exc),
            'status': 503,
            'error_class': 'degraded',
        }
    except Exception as exc:
        settle_budget_spend(user_id=str(hub_user.id), reserved_usd=reserved_usd, actual_usd=0)
        _logger.warning('voice.transcribe.failed', error=str(exc))
        return None, {
            'code': 'STT_PROVIDER_ERROR',
            'message': str(exc) or 'Speech-to-text transcription failed.',
            'status': 502,
            'error_class': 'transient',
        }

    audio_dto = multimodal.store_uploaded_attachment(
        filename=filename,
        mime_type=mime_type,
        raw_bytes=raw_bytes,
        owner=hub_user,
        kind=Attachment.KIND_AUDIO,
    )
    return {
        **result,
        'attachment_id': audio_dto['id'],
        's3_key': audio_dto['s3_key'],
        's3_uri': audio_dto['s3_uri'],
        'url': audio_dto['url'],
    }, None


def sanitize_sheet_rows(raw_rows: object) -> list[dict[str, Any]] | None:
    """Validate and normalize sheet row objects."""
    if not isinstance(raw_rows, list):
        return None
    cleaned: list[dict[str, Any]] = []
    for idx, item in enumerate(raw_rows, start=1):
        if not isinstance(item, dict):
            return None
        row_id = item.get('id', idx)
        if not isinstance(row_id, int):
            row_id = idx
        status = item.get('status', 'Active')
        if status not in ('Active', 'Review'):
            status = 'Active'
        cleaned.append(
            {
                'id': row_id,
                'service': str(item.get('service', '')).strip(),
                'category': str(item.get('category', 'General')).strip() or 'General',
                'monthly': str(item.get('monthly', '$0')).strip() or '$0',
                'status': status,
            }
        )
    return cleaned


def _get_or_init_sandbox_sheet(hub_user: HubUser) -> WorkspaceSheet:
    sheet, created = WorkspaceSheet.objects.get_or_create(
        owner=hub_user,
        defaults={
            'sheet_name': 'Q4_AI_Hub_Tracker',
            'rows': list(DEFAULT_SANDBOX_SHEET_ROWS),
        },
    )
    if not created and not sheet.rows:
        sheet.rows = list(DEFAULT_SANDBOX_SHEET_ROWS)
        sheet.save(update_fields=['rows', 'updated_at'])
    return sheet


def _serialize_sheet(
    sheet: WorkspaceSheet,
    hub_user: HubUser,
    *,
    sheet_name: str | None = None,
    rows: list[dict[str, Any]] | None = None,
    spreadsheet_id: str | None = None,
) -> dict[str, Any]:
    mode = 'oauth' if get_workspace_status(hub_user)['connected'] else 'sandbox'
    payload: dict[str, Any] = {
        'sheet_name': sheet_name or sheet.sheet_name,
        'mode': mode,
        'rows': rows if rows is not None else sheet.rows,
        'updated_at': sheet.updated_at.isoformat(),
    }
    if spreadsheet_id:
        payload['spreadsheet_id'] = spreadsheet_id
    return payload


def get_sheets_workspace_payload(
    hub_user: HubUser,
    *,
    spreadsheet_id: str | None = None,
    http_requester: Any = None,
) -> dict[str, Any]:
    """Read Google Sheets via OAuth when connected, falling back to Guest Sandbox on failure."""
    sheet = _get_or_init_sandbox_sheet(hub_user)
    token = resolve_workspace_access_token(hub_user)
    requester = http_requester or default_workspace_http_request
    if token:
        try:
            live = read_google_sheet(
                token,
                spreadsheet_id=spreadsheet_id,
                http_requester=requester,
            )
            return _serialize_sheet(
                sheet,
                hub_user,
                sheet_name=live['sheet_name'],
                rows=live['rows'],
                spreadsheet_id=live.get('spreadsheet_id'),
            )
        except Exception as exc:
            _logger.warning('workspace.sheets.read_fallback', error=str(exc))

    return _serialize_sheet(sheet, hub_user)


def save_sheets_workspace_payload(
    hub_user: HubUser,
    *,
    cleaned_rows: list[dict[str, Any]],
    sheet_name: str,
    spreadsheet_id: str | None = None,
    http_requester: Any = None,
) -> dict[str, Any]:
    """Persist sheet rows to Google Sheets (when connected) and the local WorkspaceSheet."""
    token = resolve_workspace_access_token(hub_user)
    requester = http_requester or default_workspace_http_request
    resolved_id = spreadsheet_id
    if token:
        try:
            if not resolved_id:
                live = read_google_sheet(token, http_requester=requester)
                resolved_id = live.get('spreadsheet_id')
            if resolved_id:
                write_google_sheet_rows(
                    token,
                    resolved_id,
                    cleaned_rows,
                    http_requester=requester,
                )
        except Exception as exc:
            _logger.warning('workspace.sheets.write_fallback', error=str(exc))

    sheet, _ = WorkspaceSheet.objects.update_or_create(
        owner=hub_user,
        defaults={
            'sheet_name': sheet_name,
            'rows': cleaned_rows,
        },
    )
    return _serialize_sheet(sheet, hub_user, spreadsheet_id=resolved_id)


def enqueue_rag_ingest(
    *,
    hub_user: HubUser,
    correlation_id: str,
    filename: str,
    raw_pdf_bytes: bytes,
    size_label: str,
    requested_store: str | None = None,
) -> dict[str, Any]:
    """Stage uploaded PDF in S3, create durable Run, and enqueue Celery RAG ingestion."""
    store = get_vector_store(provider=requested_store)
    doc = RagDocument.objects.create(
        owner=hub_user,
        name=filename[:255],
        pages=1,
        chunks=0,
        size=size_label,
        status=RagDocument.STATUS_INDEXING,
        vector_store=store.provider_name[:32],
        content_chunks=[],
    )

    stored_media = multimodal.store_rag_document(
        doc=doc,
        owner=hub_user,
        filename=filename,
        raw_bytes=raw_pdf_bytes,
    )

    run = Run.objects.create(
        id_correlation=correlation_id,
        owner=hub_user,
        agent_id='general',
        run_kind=Run.KIND_RAG_INGEST,
        status=Run.STATUS_QUEUED,
        progress_metadata={'stage': 'queued', 'percent': 0},
        result_pointers={
            'rag_document_id': str(doc.id),
            's3_key': doc.s3_key,
            's3_uri': doc.s3_uri,
        },
    )
    process_rag_document_task.delay(
        run_id=str(run.run_id),
        doc_id=str(doc.id),
        vector_store_provider=requested_store,
    )
    return {
        'run_id': str(run.run_id),
        'id_correlation': correlation_id,
        'status': run.status,
        'run_kind': run.run_kind,
        'poll_url': f'/api/runs/{run.run_id}',
        'document': {
            'id': str(doc.id),
            'name': doc.name,
            'pages': doc.pages,
            'chunks': doc.chunks,
            'size': doc.size,
            'status': doc.status,
            's3_key': doc.s3_key,
            's3_uri': doc.s3_uri,
            'url': stored_media['url'],
        },
    }


def enqueue_bulk_email_report(
    *,
    hub_user: HubUser,
    correlation_id: str,
    recipients: list[str],
    subject: str,
    body: str,
) -> dict[str, Any]:
    """Create durable Run and enqueue Celery bulk Email Report task."""
    run = Run.objects.create(
        id_correlation=correlation_id,
        owner=hub_user,
        agent_id=Thread.AGENT_EMAIL,
        run_kind=Run.KIND_BULK_EMAIL,
        status=Run.STATUS_QUEUED,
        progress_metadata={'stage': 'queued', 'percent': 0, 'total': len(recipients)},
    )
    send_bulk_email_report_task.delay(
        run_id=str(run.run_id),
        recipients=recipients,
        subject=subject,
        body=body,
    )
    return {
        'run_id': str(run.run_id),
        'id_correlation': correlation_id,
        'status': run.status,
        'run_kind': run.run_kind,
        'poll_url': f'/api/runs/{run.run_id}',
    }


def serialize_run(run: Run) -> dict[str, Any]:
    """Serialize Run status, progress, errors, and dynamically hydrated result presigned URLs."""
    error_payload = None
    if run.error_class or run.error_code or run.error_message:
        error_payload = {
            'code': run.error_code or 'RUN_FAILED',
            'message': run.error_message or 'Run failed.',
            'error_class': run.error_class or Run.ERROR_PERMANENT,
        }

    result_payload = dict(run.result_pointers or {})
    key_or_uri = result_payload.get('s3_uri') or result_payload.get('s3_key')
    if key_or_uri and not result_payload.get('url'):
        result_payload['url'] = media_storage.get_media_storage().generate_presigned_url(
            str(key_or_uri)
        )

    return {
        'run_id': str(run.run_id),
        'id_correlation': run.id_correlation,
        'run_kind': run.run_kind,
        'status': run.status,
        'agent_id': run.agent_id,
        'model_id': run.model_id,
        'thread_id': str(run.thread_id) if run.thread_id else None,
        'turn_id': str(run.turn_id) if run.turn_id else None,
        'input_tokens': run.input_tokens,
        'output_tokens': run.output_tokens,
        'total_tokens': run.total_tokens,
        'cost_usd': str(run.cost_usd),
        'latency_ms': run.latency_ms,
        'progress': run.progress_metadata or {},
        'result': result_payload,
        'error': error_payload,
        'created_at': run.created_at.isoformat(),
        'started_at': run.started_at.isoformat() if run.started_at else None,
        'completed_at': run.completed_at.isoformat() if run.completed_at else None,
    }
