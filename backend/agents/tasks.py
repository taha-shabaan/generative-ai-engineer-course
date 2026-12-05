"""Celery background and scheduled maintenance tasks for the 9-Agent AI Hub."""

from __future__ import annotations

import io
import time
import uuid
from datetime import date, datetime, timedelta, timezone as dt_timezone
from decimal import Decimal
from typing import Any

from celery import shared_task
from django.db import connection, transaction
from django.db.models import Count, Sum
from django.utils import timezone

from agents import observability, storage as media_storage
from agents.budget import sync_daily_spend_counters, sync_fx_rates_to_cache
from agents.models import (
    LANGGRAPH_CHECKPOINT_TABLES,
    Attachment,
    DailyCostRollup,
    HubUser,
    RagDocument,
    Run,
    Thread,
    purge_langgraph_checkpoints,
)
from agents.observability import bind_run_context, clear_run_context
from agents.vector_store import extract_document_chunks, get_vector_store
from agents.workspace_oauth import resolve_workspace_access_token
from ai_engine.workspace import default_workspace_http_request, send_gmail_message

_logger = observability.get_logger('agents.tasks')


@shared_task(bind=True, name='agents.tasks.process_rag_document_task')
def process_rag_document_task(
    self,
    *,
    run_id: str,
    doc_id: str,
    vector_store_provider: str | None = None,
) -> dict[str, Any]:
    """Fetch staged PDF from S3, extract & chunk text, index into Vector Store, and settle Run."""
    start_ts = time.monotonic()
    run = Run.objects.filter(run_id=run_id).first()
    doc = RagDocument.objects.filter(id=doc_id).first()
    if run is None or doc is None:
        return {'status': 'missing', 'run_id': run_id, 'doc_id': doc_id}

    bind_run_context(run_id=str(run.run_id), id_correlation=run.id_correlation)
    try:
        run.status = Run.STATUS_RUNNING
        run.started_at = timezone.now()
        run.progress_metadata = {'stage': 'fetching_s3', 'percent': 15}
        run.save(update_fields=['status', 'started_at', 'progress_metadata', 'updated_at'])

        storage = media_storage.get_media_storage()
        raw_bytes = storage.get_bytes(doc.s3_uri or doc.s3_key)

        run.progress_metadata = {'stage': 'chunking_and_indexing', 'percent': 55}
        run.save(update_fields=['progress_metadata', 'updated_at'])

        pages, text_chunks = extract_document_chunks(io.BytesIO(raw_bytes))
        store = get_vector_store(provider=vector_store_provider)

        doc.pages = pages
        doc.chunks = max(1, len(text_chunks))
        doc.content_chunks = text_chunks
        doc.vector_store = store.provider_name[:32]
        doc.status = RagDocument.STATUS_READY
        doc.save(
            update_fields=['pages', 'chunks', 'content_chunks', 'vector_store', 'status']
        )

        latency_ms = max(1, int((time.monotonic() - start_ts) * 1000))
        result_pointers = {
            'rag_document_id': str(doc.id),
            'name': doc.name,
            'pages': doc.pages,
            'chunks': doc.chunks,
            'size': doc.size,
            'status': doc.status,
            's3_key': doc.s3_key,
            's3_uri': doc.s3_uri,
        }
        run.status = Run.STATUS_SUCCEEDED
        run.latency_ms = latency_ms
        run.progress_metadata = {'stage': 'completed', 'percent': 100}
        run.result_pointers = result_pointers
        run.completed_at = timezone.now()
        run.save(
            update_fields=[
                'status',
                'latency_ms',
                'progress_metadata',
                'result_pointers',
                'completed_at',
                'updated_at',
            ]
        )
        _logger.info(
            'rag.ingest.completed',
            str_workflow_id='agents.rag.ingest',
            str_step_id='process_rag_document_task',
            str_status='success',
            num_duration_ms=latency_ms,
            doc_id=str(doc.id),
            chunks=doc.chunks,
        )
        return result_pointers
    except Exception as exc:
        latency_ms = max(1, int((time.monotonic() - start_ts) * 1000))
        error_class = Run.ERROR_TRANSIENT if isinstance(exc, (OSError, TimeoutError)) else Run.ERROR_PERMANENT
        doc.status = RagDocument.STATUS_FAILED
        doc.save(update_fields=['status'])

        run.status = Run.STATUS_FAILED
        run.latency_ms = latency_ms
        run.error_class = error_class
        run.error_code = 'RAG_INGEST_FAILED'
        run.error_message = str(exc) or 'Failed to index RAG document.'
        run.completed_at = timezone.now()
        run.save(
            update_fields=[
                'status',
                'latency_ms',
                'error_class',
                'error_code',
                'error_message',
                'completed_at',
                'updated_at',
            ]
        )
        _logger.error(
            'rag.ingest.failed',
            str_workflow_id='agents.rag.ingest',
            str_step_id='process_rag_document_task',
            str_status='failure',
            str_error_class=error_class,
            str_error_code='RAG_INGEST_FAILED',
            str_error_message=run.error_message,
            num_duration_ms=latency_ms,
            doc_id=str(doc.id),
        )
        return {'status': 'failed', 'run_id': run_id, 'error': run.error_message}
    finally:
        clear_run_context()


@shared_task(bind=True, name='agents.tasks.send_bulk_email_report_task')
def send_bulk_email_report_task(
    self,
    *,
    run_id: str,
    recipients: list[str],
    subject: str,
    body: str,
) -> dict[str, Any]:
    """Deliver a bulk Email Report asynchronously (sandboxed for guests, Gmail API for OAuth)."""
    start_ts = time.monotonic()
    run = Run.objects.select_related('owner').filter(run_id=run_id).first()
    if run is None:
        return {'status': 'missing', 'run_id': run_id}

    bind_run_context(run_id=str(run.run_id), id_correlation=run.id_correlation)
    try:
        run.status = Run.STATUS_RUNNING
        run.started_at = timezone.now()
        run.progress_metadata = {'stage': 'preparing_recipients', 'percent': 10, 'total': len(recipients)}
        run.save(update_fields=['status', 'started_at', 'progress_metadata', 'updated_at'])

        access_token = resolve_workspace_access_token(run.owner)
        is_sandbox = run.owner.owner_type == HubUser.OWNER_PUBLIC or not access_token
        mode = 'sandbox' if is_sandbox else 'oauth'

        sent_recipients: list[str] = []
        failed_recipients: list[dict[str, str]] = []

        for idx, recipient in enumerate(recipients, start=1):
            if is_sandbox:
                sent_recipients.append(recipient)
            else:
                try:
                    send_gmail_message(
                        access_token=access_token,
                        to=recipient,
                        subject=subject,
                        body_text=body,
                        http_requester=default_workspace_http_request,
                    )
                    sent_recipients.append(recipient)
                except Exception as exc:
                    failed_recipients.append({'recipient': recipient, 'error': str(exc)})

            percent = min(95, int((idx / max(1, len(recipients))) * 90) + 5)
            run.progress_metadata = {
                'stage': 'delivering',
                'percent': percent,
                'processed': idx,
                'total': len(recipients),
            }
            run.save(update_fields=['progress_metadata', 'updated_at'])

        latency_ms = max(1, int((time.monotonic() - start_ts) * 1000))
        result_pointers = {
            'mode': mode,
            'simulated': is_sandbox,
            'subject': subject,
            'sent_count': len(sent_recipients),
            'failed_count': len(failed_recipients),
            'recipients': sent_recipients,
            'failures': failed_recipients,
        }

        if failed_recipients and not sent_recipients:
            run.status = Run.STATUS_FAILED
            run.error_class = Run.ERROR_TRANSIENT
            run.error_code = 'BULK_EMAIL_DELIVERY_FAILED'
            run.error_message = 'All bulk email deliveries failed.'
            _logger.error(
                'email.bulk.failed',
                str_workflow_id='agents.email.bulk',
                str_step_id='send_bulk_email_report_task',
                str_status='failure',
                str_error_class=Run.ERROR_TRANSIENT,
                str_error_code='BULK_EMAIL_DELIVERY_FAILED',
                str_error_message=run.error_message,
                num_duration_ms=latency_ms,
                failed_count=len(failed_recipients),
            )
        else:
            run.status = Run.STATUS_SUCCEEDED
            if failed_recipients:
                run.error_class = Run.ERROR_DEGRADED
                run.error_code = 'PARTIAL_DELIVERY'
                run.error_message = f'{len(failed_recipients)} recipient(s) failed delivery.'
                _logger.warning(
                    'email.bulk.partial_delivery',
                    str_workflow_id='agents.email.bulk',
                    str_step_id='send_bulk_email_report_task',
                    str_status='degraded',
                    sent_count=len(sent_recipients),
                    failed_count=len(failed_recipients),
                )

        run.latency_ms = latency_ms
        run.progress_metadata = {'stage': 'completed', 'percent': 100, 'processed': len(recipients), 'total': len(recipients)}
        run.result_pointers = result_pointers
        run.completed_at = timezone.now()
        run.save(
            update_fields=[
                'status',
                'latency_ms',
                'error_class',
                'error_code',
                'error_message',
                'progress_metadata',
                'result_pointers',
                'completed_at',
                'updated_at',
            ]
        )
        return result_pointers
    except Exception as exc:
        latency_ms = max(1, int((time.monotonic() - start_ts) * 1000))
        run.status = Run.STATUS_FAILED
        run.latency_ms = latency_ms
        run.error_class = Run.ERROR_TRANSIENT
        run.error_code = 'BULK_EMAIL_ERROR'
        run.error_message = str(exc) or 'Bulk email job failed.'
        run.completed_at = timezone.now()
        run.save(
            update_fields=[
                'status',
                'latency_ms',
                'error_class',
                'error_code',
                'error_message',
                'completed_at',
                'updated_at',
            ]
        )
        _logger.error(
            'email.bulk.error',
            str_workflow_id='agents.email.bulk',
            str_step_id='send_bulk_email_report_task',
            str_status='failure',
            str_error_class=Run.ERROR_TRANSIENT,
            str_error_code='BULK_EMAIL_ERROR',
            str_error_message=run.error_message,
            num_duration_ms=latency_ms,
        )
        return {'status': 'failed', 'run_id': run_id, 'error': run.error_message}
    finally:
        clear_run_context()


@shared_task(name='agents.tasks.prune_stale_langgraph_checkpoints')
def prune_stale_langgraph_checkpoints(*, retention_days: int = 30) -> dict[str, int]:
    """Prune orphaned or stale LangGraph PostgresSaver checkpoints beyond retention_days."""
    task_id = f'beat_{uuid.uuid4().hex[:12]}'
    bind_run_context(run_id=task_id, id_correlation=f'cor_{task_id}')
    try:
        cutoff = timezone.now() - timedelta(days=max(1, int(retention_days)))
        stale_thread_ids = list(
            Thread.objects.filter(updated_at__lt=cutoff).values_list('thread_id', flat=True)
        )
        stale_str_ids = [str(tid) for tid in stale_thread_ids]
        deleted_rows = 0

        with connection.cursor() as cursor:
            for table in LANGGRAPH_CHECKPOINT_TABLES:
                cursor.execute('SELECT to_regclass(%s)', [table])
                if cursor.fetchone()[0] is None:
                    continue
                cursor.execute(
                    f'DELETE FROM {table} WHERE thread_id NOT IN (SELECT thread_id::text FROM threads)'
                )
                deleted_rows += max(0, int(cursor.rowcount or 0))
                if stale_str_ids:
                    cursor.execute(
                        f'DELETE FROM {table} WHERE thread_id = ANY(%s)',
                        [stale_str_ids],
                    )
                    deleted_rows += max(0, int(cursor.rowcount or 0))

        _logger.info(
            'maintenance.checkpoints.pruned',
            stale_threads=len(stale_str_ids),
            deleted_rows=deleted_rows,
        )
        return {'stale_threads': len(stale_str_ids), 'deleted_rows': deleted_rows}
    finally:
        clear_run_context()


@shared_task(name='agents.tasks.cleanup_expired_guest_sandboxes')
def cleanup_expired_guest_sandboxes(*, ttl_days: int = 14) -> dict[str, int]:
    """Delete expired Guest Sandbox visitors (inactive > ttl_days), their checkpoints, and S3 objects."""
    task_id = f'beat_{uuid.uuid4().hex[:12]}'
    bind_run_context(run_id=task_id, id_correlation=f'cor_{task_id}')
    try:
        cutoff = timezone.now() - timedelta(days=max(1, int(ttl_days)))
        expired_users = list(
            HubUser.objects.filter(owner_type=HubUser.OWNER_PUBLIC, last_active_at__lt=cutoff)
        )
        if not expired_users:
            return {'deleted_users': 0, 'deleted_threads': 0, 'deleted_s3_objects': 0}

        user_ids = [u.id for u in expired_users]
        threads = list(Thread.objects.filter(owner_id__in=user_ids).prefetch_related('turns'))
        thread_ids = [str(t.thread_id) for t in threads]

        s3_targets = media_storage.collect_s3_targets(
            attachments=Attachment.objects.filter(owner_id__in=user_ids),
            rag_documents=RagDocument.objects.filter(owner_id__in=user_ids),
            turns=[turn for thread in threads for turn in thread.turns.all()],
        )

        with transaction.atomic():
            if thread_ids:
                purge_langgraph_checkpoints(thread_ids)
            deleted_count, _ = HubUser.objects.filter(id__in=user_ids).delete()

        deleted_s3 = 0
        if s3_targets:
            deleted_s3 = media_storage.get_media_storage().delete_objects(s3_targets)

        _logger.info(
            'maintenance.guest_sandbox.cleaned',
            deleted_users=len(user_ids),
            deleted_threads=len(thread_ids),
            deleted_s3_objects=deleted_s3,
            cascade_rows=deleted_count,
        )
        return {
            'deleted_users': len(user_ids),
            'deleted_threads': len(thread_ids),
            'deleted_s3_objects': deleted_s3,
        }
    finally:
        clear_run_context()


@shared_task(name='agents.tasks.rollup_daily_usd_costs')
def rollup_daily_usd_costs(*, target_date: str | None = None) -> dict[str, Any]:
    """Aggregate canonical USD Run costs for target_date (UTC) into DailyCostRollup and sync Redis."""
    task_id = f'beat_{uuid.uuid4().hex[:12]}'
    bind_run_context(run_id=task_id, id_correlation=f'cor_{task_id}')
    try:
        if target_date:
            day = date.fromisoformat(target_date)
        else:
            day = datetime.now(dt_timezone.utc).date()

        day_start = datetime(day.year, day.month, day.day, tzinfo=dt_timezone.utc)
        day_end = day_start + timedelta(days=1)
        month_start = datetime(day.year, day.month, 1, tzinfo=dt_timezone.utc)

        daily_rows = list(
            Run.objects.filter(created_at__gte=day_start, created_at__lt=day_end)
            .values('owner_id')
            .annotate(
                total_cost=Sum('cost_usd'),
                total_tokens=Sum('total_tokens'),
                run_count=Count('run_id'),
            )
        )

        per_user_daily: dict[str, Decimal] = {}
        global_daily_cost = Decimal('0.000000')
        global_daily_tokens = 0
        global_daily_runs = 0

        for row in daily_rows:
            owner_id = row['owner_id']
            cost = row['total_cost'] or Decimal('0.000000')
            tokens = int(row['total_tokens'] or 0)
            count = int(row['run_count'] or 0)
            per_user_daily[str(owner_id)] = cost
            global_daily_cost += cost
            global_daily_tokens += tokens
            global_daily_runs += count
            DailyCostRollup.objects.update_or_create(
                date=day,
                owner_id=owner_id,
                defaults={
                    'total_cost_usd': cost,
                    'total_tokens': tokens,
                    'run_count': count,
                },
            )

        DailyCostRollup.objects.update_or_create(
            date=day,
            owner=None,
            defaults={
                'total_cost_usd': global_daily_cost,
                'total_tokens': global_daily_tokens,
                'run_count': global_daily_runs,
            },
        )

        monthly_rows = list(
            Run.objects.filter(created_at__gte=month_start, created_at__lt=day_end)
            .values('owner_id')
            .annotate(total_cost=Sum('cost_usd'))
        )
        per_user_monthly: dict[str, Decimal] = {}
        global_monthly_cost = Decimal('0.000000')
        for row in monthly_rows:
            cost = row['total_cost'] or Decimal('0.000000')
            per_user_monthly[str(row['owner_id'])] = cost
            global_monthly_cost += cost

        sync_daily_spend_counters(
            day_str=day.strftime('%Y-%m-%d'),
            month_str=day.strftime('%Y-%m'),
            per_user_daily_usd=per_user_daily,
            global_daily_usd=global_daily_cost,
            per_user_monthly_usd=per_user_monthly,
            global_monthly_usd=global_monthly_cost,
        )

        _logger.info(
            'maintenance.cost_rollup.completed',
            date=day.isoformat(),
            user_count=len(per_user_daily),
            global_cost_usd=str(global_daily_cost),
        )
        return {
            'date': day.isoformat(),
            'user_count': len(per_user_daily),
            'global_cost_usd': str(global_daily_cost),
        }
    finally:
        clear_run_context()


@shared_task(name='agents.tasks.sync_fx_rates')
def sync_fx_rates() -> dict[str, Any]:
    """Refresh USD FX rates into Redis cache with static fallback."""
    task_id = f'beat_{uuid.uuid4().hex[:12]}'
    bind_run_context(run_id=task_id, id_correlation=f'cor_{task_id}')
    try:
        result = sync_fx_rates_to_cache()
        _logger.info(
            'maintenance.fx_rates.synced',
            source=result['source'],
            currencies=list(result['rates'].keys()),
        )
        return result
    finally:
        clear_run_context()


@shared_task(name='agents.tasks.dispatch_outbox_event_task')
def dispatch_outbox_event_task(event_id: str) -> dict[str, Any]:
    """Fast-path on_commit task that leases and fans out a single OutboxEvent."""
    from agents.events.bus import dispatch_outbox_events

    dispatched = dispatch_outbox_events(event_ids=[event_id], eager=False)
    return {'event_id': event_id, 'dispatched': dispatched}


@shared_task(name='agents.tasks.sweep_outbox_events')
def sweep_outbox_events(*, batch_size: int = 100) -> dict[str, Any]:
    """15-second Celery Beat sweeper for pending and stale-locked OutboxEvent rows."""
    from agents.events.bus import dispatch_outbox_events

    dispatched = dispatch_outbox_events(batch_size=batch_size, eager=False)
    return {'dispatched': dispatched}


@shared_task(bind=True, name='agents.tasks.consume_outbox_event_task')
def consume_outbox_event_task(
    self,
    *,
    event_id: str,
    consumer_name: str,
) -> dict[str, Any]:
    """Execute one isolated Domain Event consumer with exponential-backoff retries."""
    from agents.events.bus import MAX_CONSUMER_RETRIES, consume_outbox_event

    def _celery_retry(countdown: float, exc: Exception) -> None:
        raise self.retry(exc=exc, countdown=countdown, max_retries=MAX_CONSUMER_RETRIES)

    attempt = int(getattr(self.request, 'retries', 0) or 0)
    status = consume_outbox_event(
        event_id=event_id,
        consumer_name=consumer_name,
        attempt=attempt,
        max_retries=MAX_CONSUMER_RETRIES,
        eager=False,
        retry_callback=_celery_retry,
    )
    return {'event_id': event_id, 'consumer_name': consumer_name, 'status': str(status)}


@shared_task(name='agents.tasks.prune_outbox_events')
def prune_outbox_events(*, days: int | None = None) -> dict[str, Any]:
    """Prune dispatched OutboxEvent rows older than the retention window."""
    from agents.events.bus import DEFAULT_PRUNE_DAYS, prune_dispatched_outbox_events

    effective_days = DEFAULT_PRUNE_DAYS if days is None else days
    deleted = prune_dispatched_outbox_events(days=effective_days)
    return {'deleted': deleted}
