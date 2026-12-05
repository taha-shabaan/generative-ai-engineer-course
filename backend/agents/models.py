import uuid
from collections.abc import Sequence
from decimal import Decimal

from django.contrib.postgres.indexes import GinIndex
from django.contrib.postgres.search import SearchVectorField
from django.db import connection, models
from django.utils import timezone

LANGGRAPH_CHECKPOINT_TABLES = ('checkpoints', 'checkpoint_blobs', 'checkpoint_writes')


def purge_langgraph_checkpoints(thread_ids: Sequence[str]) -> None:
    """Delete LangGraph PostgresSaver checkpoint rows for the given thread IDs if tables exist."""
    ids = [str(tid) for tid in thread_ids if str(tid)]
    if not ids:
        return
    with connection.cursor() as cursor:
        for table in LANGGRAPH_CHECKPOINT_TABLES:
            cursor.execute('SELECT to_regclass(%s)', [table])
            if cursor.fetchone()[0] is not None:
                cursor.execute(f'DELETE FROM {table} WHERE thread_id = ANY(%s)', [ids])


class HubUser(models.Model):
    """Hybrid Visitor Identity backing Guest Sandbox cookies and Google OAuth accounts."""

    OWNER_PUBLIC = 'public'
    OWNER_OAUTH = 'oauth'
    OWNER_TYPE_CHOICES = [
        (OWNER_PUBLIC, 'Public Visitor'),
        (OWNER_OAUTH, 'Google OAuth'),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner_type = models.CharField(max_length=16, choices=OWNER_TYPE_CHOICES, default=OWNER_PUBLIC)
    visitor_id = models.CharField(max_length=64, unique=True, null=True, blank=True)
    oauth_sub = models.CharField(max_length=255, unique=True, null=True, blank=True)
    display_name = models.CharField(max_length=150, blank=True, default='')
    email = models.EmailField(blank=True, default='')
    avatar_url = models.URLField(blank=True, default='')
    turns_used_24h = models.PositiveIntegerField(default=0)
    turns_window_started_at = models.DateTimeField(default=timezone.now)
    last_active_at = models.DateTimeField(auto_now=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'hub_users'

    def __str__(self) -> str:
        return f'{self.owner_type}:{self.visitor_id or self.oauth_sub or self.id}'


class WorkspaceOAuthCredential(models.Model):
    """Encrypted Google Workspace OAuth refresh/access tokens stored separately from Supabase identity."""

    owner = models.OneToOneField(
        HubUser,
        on_delete=models.CASCADE,
        related_name='workspace_credential',
    )
    encrypted_refresh_token = models.TextField(blank=True, default='')
    encrypted_access_token = models.TextField(blank=True, default='')
    granted_scopes = models.JSONField(default=list, blank=True)
    token_expires_at = models.DateTimeField(null=True, blank=True)
    connected_email = models.EmailField(blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'workspace_oauth_credentials'

    def __str__(self) -> str:
        return f'workspace_cred:{self.owner_id}'


class Thread(models.Model):
    """Persistent conversation thread bound to one Specialized Agent and shared with LangGraph."""

    AGENT_GENERAL = 'general'
    AGENT_WEATHER = 'weather'
    AGENT_EMAIL = 'email'
    AGENT_SHEETS = 'sheets'
    AGENT_FOOD = 'food'
    AGENT_IMAGE = 'image'
    AGENT_CODING = 'coding'
    AGENT_CHOICES = [
        (AGENT_GENERAL, 'General'),
        (AGENT_WEATHER, 'Weather'),
        (AGENT_EMAIL, 'Email'),
        (AGENT_SHEETS, 'Sheets'),
        (AGENT_FOOD, 'Food'),
        (AGENT_IMAGE, 'Image'),
        (AGENT_CODING, 'Coding'),
    ]

    thread_id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner = models.ForeignKey(HubUser, on_delete=models.CASCADE, related_name='threads')
    agent_id = models.CharField(max_length=32, choices=AGENT_CHOICES, default=AGENT_GENERAL)
    title = models.CharField(max_length=255, default='New chat')
    is_title_custom = models.BooleanField(default=False)
    is_pinned = models.BooleanField(default=False)
    last_model_profile_id = models.CharField(max_length=128, blank=True, default='')
    aggregate_version = models.PositiveIntegerField(default=1)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'threads'
        ordering = ['-is_pinned', '-updated_at']
        indexes = [
            models.Index(fields=['owner', '-is_pinned', '-updated_at']),
        ]

    def __str__(self) -> str:
        return f'{self.thread_id} ({self.agent_id})'


class Turn(models.Model):
    """Individual user or assistant turn within a Thread."""

    ROLE_USER = 'user'
    ROLE_ASSISTANT = 'assistant'
    ROLE_CHOICES = [
        (ROLE_USER, 'User'),
        (ROLE_ASSISTANT, 'Assistant'),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    thread = models.ForeignKey(
        Thread,
        on_delete=models.CASCADE,
        related_name='turns',
        db_column='thread_id',
    )
    role = models.CharField(max_length=16, choices=ROLE_CHOICES)
    content = models.TextField()
    model_profile_id = models.CharField(max_length=128, blank=True, null=True)
    model_name = models.CharField(max_length=128, blank=True, null=True)
    model_tier = models.CharField(max_length=16, blank=True, null=True)
    latency_ms = models.PositiveIntegerField(blank=True, null=True)
    toggles = models.JSONField(default=dict, blank=True)
    artifacts = models.JSONField(default=list, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'turns'
        ordering = ['created_at']

    def __str__(self) -> str:
        return f'{self.thread_id}:{self.role}:{self.id}'


class WorkspaceSheet(models.Model):
    """Per-user editable sheet workspace (Private Drive in OAuth mode, Demo Sandbox for guests)."""

    owner = models.OneToOneField(
        HubUser,
        on_delete=models.CASCADE,
        related_name='workspace_sheet',
    )
    sheet_name = models.CharField(max_length=150, default='Q4_AI_Hub_Tracker')
    rows = models.JSONField(default=list, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'workspace_sheets'

    def __str__(self) -> str:
        return f'{self.owner_id}:{self.sheet_name}'


class RagDocument(models.Model):
    """Uploaded PDF document indexed for Agent 07 RAG grounding."""

    STATUS_INDEXING = 'indexing'
    STATUS_READY = 'ready'
    STATUS_FAILED = 'failed'
    STATUS_CHOICES = [
        (STATUS_INDEXING, 'Indexing'),
        (STATUS_READY, 'Ready'),
        (STATUS_FAILED, 'Failed'),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner = models.ForeignKey(
        HubUser,
        on_delete=models.CASCADE,
        related_name='rag_documents',
    )
    thread = models.ForeignKey(
        Thread,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='rag_documents',
    )
    name = models.CharField(max_length=255)
    pages = models.PositiveIntegerField(default=1)
    chunks = models.PositiveIntegerField(default=1)
    size = models.CharField(max_length=32, default='1 KB')
    status = models.CharField(max_length=16, choices=STATUS_CHOICES, default=STATUS_READY)
    vector_store = models.CharField(max_length=32, default='pgvector')
    s3_key = models.CharField(max_length=512, blank=True, default='')
    s3_uri = models.CharField(max_length=1024, blank=True, default='')
    content_chunks = models.JSONField(default=list, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'rag_documents'
        ordering = ['-created_at']

    def __str__(self) -> str:
        return f'{self.name} ({self.status})'


class Attachment(models.Model):
    """Staged user-uploaded binary attachment backed by canonical S3 key/URI."""

    KIND_IMAGE = 'image'
    KIND_AUDIO = 'audio'
    KIND_DOCUMENT = 'document'
    KIND_CHOICES = [
        (KIND_IMAGE, 'Image'),
        (KIND_AUDIO, 'Audio'),
        (KIND_DOCUMENT, 'Document'),
    ]

    id = models.CharField(primary_key=True, max_length=64)
    owner = models.ForeignKey(
        HubUser,
        on_delete=models.CASCADE,
        related_name='attachments',
    )
    thread = models.ForeignKey(
        Thread,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='attachments',
    )
    kind = models.CharField(max_length=16, choices=KIND_CHOICES, default=KIND_IMAGE)
    filename = models.CharField(max_length=255)
    mime_type = models.CharField(max_length=128)
    size_bytes = models.PositiveIntegerField(default=0)
    s3_key = models.CharField(max_length=512, blank=True, default='')
    s3_uri = models.CharField(max_length=1024, blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'attachments'
        ordering = ['-created_at']

    def __str__(self) -> str:
        return f'{self.id}:{self.filename}'


class Run(models.Model):
    """Durable Postgres Run ledger for interactive Turns, async jobs, and scheduled tasks."""

    KIND_TURN = 'turn'
    KIND_RAG_INGEST = 'rag_ingest'
    KIND_BULK_EMAIL = 'bulk_email'
    KIND_MAINTENANCE = 'maintenance'
    KIND_CHOICES = [
        (KIND_TURN, 'Interactive Turn'),
        (KIND_RAG_INGEST, 'RAG Document Ingest'),
        (KIND_BULK_EMAIL, 'Bulk Email Report'),
        (KIND_MAINTENANCE, 'Scheduled Maintenance'),
    ]

    STATUS_QUEUED = 'queued'
    STATUS_RUNNING = 'running'
    STATUS_SUCCEEDED = 'succeeded'
    STATUS_FAILED = 'failed'
    STATUS_CANCELLED = 'cancelled'
    STATUS_CHOICES = [
        (STATUS_QUEUED, 'Queued'),
        (STATUS_RUNNING, 'Running'),
        (STATUS_SUCCEEDED, 'Succeeded'),
        (STATUS_FAILED, 'Failed'),
        (STATUS_CANCELLED, 'Cancelled'),
    ]

    ERROR_TRANSIENT = 'transient'
    ERROR_PERMANENT = 'permanent'
    ERROR_DEGRADED = 'degraded'
    ERROR_FATAL = 'fatal'
    ERROR_CLASS_CHOICES = [
        ('', 'None'),
        (ERROR_TRANSIENT, 'Transient'),
        (ERROR_PERMANENT, 'Permanent'),
        (ERROR_DEGRADED, 'Degraded'),
        (ERROR_FATAL, 'Fatal'),
    ]

    run_id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    id_correlation = models.CharField(max_length=128, db_index=True)
    owner = models.ForeignKey(
        HubUser,
        on_delete=models.CASCADE,
        related_name='runs',
    )
    thread = models.ForeignKey(
        Thread,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='runs',
    )
    turn = models.ForeignKey(
        Turn,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='runs',
    )
    agent_id = models.CharField(max_length=32, blank=True, default='')
    model_id = models.CharField(max_length=128, blank=True, default='')
    run_kind = models.CharField(max_length=32, choices=KIND_CHOICES, default=KIND_TURN)
    status = models.CharField(max_length=16, choices=STATUS_CHOICES, default=STATUS_QUEUED, db_index=True)
    input_tokens = models.PositiveIntegerField(default=0)
    output_tokens = models.PositiveIntegerField(default=0)
    total_tokens = models.PositiveIntegerField(default=0)
    cost_usd = models.DecimalField(max_digits=12, decimal_places=6, default=Decimal('0.000000'))
    latency_ms = models.PositiveIntegerField(null=True, blank=True)
    error_class = models.CharField(max_length=16, choices=ERROR_CLASS_CHOICES, blank=True, default='')
    error_code = models.CharField(max_length=64, blank=True, default='')
    error_message = models.TextField(blank=True, default='')
    progress_metadata = models.JSONField(default=dict, blank=True)
    result_pointers = models.JSONField(default=dict, blank=True)
    started_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'runs'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['owner', '-created_at']),
            models.Index(fields=['run_kind', 'status']),
        ]

    def __str__(self) -> str:
        return f'{self.run_id} ({self.run_kind}:{self.status})'


class DailyCostRollup(models.Model):
    """Daily canonical USD cost rollup per HubUser and globally (owner=None)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    date = models.DateField(db_index=True)
    owner = models.ForeignKey(
        HubUser,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='daily_cost_rollups',
    )
    total_cost_usd = models.DecimalField(
        max_digits=12,
        decimal_places=6,
        default=Decimal('0.000000'),
    )
    run_count = models.PositiveIntegerField(default=0)
    total_tokens = models.PositiveIntegerField(default=0)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'daily_cost_rollups'
        ordering = ['-date']
        constraints = [
            models.UniqueConstraint(
                fields=['date', 'owner'],
                name='uniq_daily_cost_rollup_date_owner',
            ),
            models.UniqueConstraint(
                fields=['date'],
                condition=models.Q(owner__isnull=True),
                name='uniq_daily_cost_rollup_global_date',
            ),
        ]

    def __str__(self) -> str:
        scope = str(self.owner_id) if self.owner_id else 'global'
        return f'{self.date}:{scope}=${self.total_cost_usd}'


class OutboxEvent(models.Model):
    """PostgreSQL Transactional Outbox row for reliable at-least-once Domain Event dispatch."""

    STATUS_PENDING = 'pending'
    STATUS_PUBLISHING = 'publishing'
    STATUS_DISPATCHED = 'dispatched'
    STATUS_CHOICES = [
        (STATUS_PENDING, 'Pending'),
        (STATUS_PUBLISHING, 'Publishing'),
        (STATUS_DISPATCHED, 'Dispatched'),
    ]

    event_id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    event_type = models.CharField(max_length=128, db_index=True)
    schema_version = models.CharField(max_length=16, default='1.0.0')
    aggregate_type = models.CharField(max_length=64)
    aggregate_id = models.CharField(max_length=128, db_index=True)
    aggregate_version = models.PositiveIntegerField(null=True, blank=True)
    id_correlation = models.CharField(max_length=128, db_index=True)
    payload = models.JSONField(default=dict, blank=True)
    occurred_at = models.DateTimeField(default=timezone.now, db_index=True)
    status = models.CharField(
        max_length=16,
        choices=STATUS_CHOICES,
        default=STATUS_PENDING,
        db_index=True,
    )
    locked_at = models.DateTimeField(null=True, blank=True, db_index=True)
    dispatched_at = models.DateTimeField(null=True, blank=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'outbox_events'
        ordering = ['created_at']
        indexes = [
            models.Index(fields=['status', 'locked_at', 'created_at']),
            models.Index(fields=['status', 'dispatched_at']),
        ]

    def __str__(self) -> str:
        return f'{self.event_type}:{self.event_id} ({self.status})'


class ProcessedEvent(models.Model):
    """Transaction-scoped consumer idempotency ledger keyed by (event_id, consumer_name)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    event_id = models.UUIDField(db_index=True)
    consumer_name = models.CharField(max_length=128, db_index=True)
    processed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'processed_events'
        constraints = [
            models.UniqueConstraint(
                fields=['event_id', 'consumer_name'],
                name='uniq_processed_event_consumer',
            ),
        ]

    def __str__(self) -> str:
        return f'{self.consumer_name}:{self.event_id}'


class DeadLetterEvent(models.Model):
    """Dead-letter store for failed Domain Event consumers awaiting operator replay."""

    STATUS_OPEN = 'open'
    STATUS_REPLAYED = 'replayed'
    STATUS_CHOICES = [
        (STATUS_OPEN, 'Open'),
        (STATUS_REPLAYED, 'Replayed'),
    ]

    ERROR_TRANSIENT = 'transient'
    ERROR_PERMANENT = 'permanent'
    ERROR_CLASS_CHOICES = [
        (ERROR_TRANSIENT, 'Transient'),
        (ERROR_PERMANENT, 'Permanent'),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    event_id = models.UUIDField(db_index=True)
    consumer_name = models.CharField(max_length=128, db_index=True)
    event_type = models.CharField(max_length=128, db_index=True)
    id_correlation = models.CharField(max_length=128, db_index=True)
    error_class = models.CharField(
        max_length=16,
        choices=ERROR_CLASS_CHOICES,
        default=ERROR_PERMANENT,
    )
    error_code = models.CharField(max_length=64, blank=True, default='')
    error_message = models.TextField(blank=True, default='')
    retry_count = models.PositiveIntegerField(default=0)
    payload_snapshot = models.JSONField(default=dict, blank=True)
    status = models.CharField(
        max_length=16,
        choices=STATUS_CHOICES,
        default=STATUS_OPEN,
        db_index=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    replayed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = 'dead_letter_events'
        ordering = ['-created_at']
        constraints = [
            models.UniqueConstraint(
                fields=['event_id', 'consumer_name'],
                name='uniq_dlq_event_consumer',
            ),
        ]

    def __str__(self) -> str:
        return f'{self.consumer_name}:{self.event_type}:{self.status}'


class ThreadSummary(models.Model):
    """Denormalized, GIN-indexed Thread Summary read projection for fast sidebar listing and search."""

    thread_id = models.UUIDField(primary_key=True, editable=False)
    owner = models.ForeignKey(HubUser, on_delete=models.CASCADE, related_name='thread_summaries')
    agent_id = models.CharField(max_length=32, choices=Thread.AGENT_CHOICES, default=Thread.AGENT_GENERAL)
    title = models.CharField(max_length=255, default='New chat')
    is_title_custom = models.BooleanField(default=False)
    is_pinned = models.BooleanField(default=False)
    turn_count = models.PositiveIntegerField(default=0)
    last_message_preview = models.TextField(blank=True, default='')
    search_text = models.TextField(blank=True, default='')
    search_vector = SearchVectorField(null=True, blank=True)
    last_aggregate_version = models.PositiveIntegerField(default=0)
    last_occurred_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = 'thread_summaries'
        ordering = ['-is_pinned', '-updated_at']
        indexes = [
            models.Index(fields=['owner', '-is_pinned', '-updated_at']),
            GinIndex(fields=['search_vector'], name='idx_thread_summary_search_vec'),
        ]

    def __str__(self) -> str:
        return f'{self.thread_id} ({self.title})'



