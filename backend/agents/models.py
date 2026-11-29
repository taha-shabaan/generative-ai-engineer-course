import uuid

from django.db import models
from django.utils import timezone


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
