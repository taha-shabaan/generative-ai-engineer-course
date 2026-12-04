import uuid
from collections.abc import Sequence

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

