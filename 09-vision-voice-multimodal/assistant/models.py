import uuid
from django.conf import settings
from django.db import models


# Create your models here.

class TurnRole(models.TextChoices):
    USER = "user", "User"
    ASSISTANT = "assistant", "Assistant"


class ActionMode(models.TextChoices):
    VISION = "vision", "Analyze Photo"
    GENERATE_IMAGE = "generate_image", "Generate / Edit Image"
    VOICE = "voice", "Voice Q&A"


class ConversationThread(models.Model):
    """Groups multimodal turns under an anonymous guest session (or future user)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    session_key = models.CharField(max_length=64, db_index=True)
    # Reserved for v2 when authentication is enabled
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="assistant_threads",
    )
    title = models.CharField(max_length=120, default="New Conversation")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at"]
        indexes = [
            models.Index(fields=["session_key", "-updated_at"]),
        ]

    def __str__(self) -> str:
        return f"{self.title} ({self.id})"


class Turn(models.Model):
    """One message in a thread: user input or AI response (structured card, image, audio)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    thread = models.ForeignKey(
        ConversationThread,
        on_delete=models.CASCADE,
        related_name="turns",
    )
    role = models.CharField(max_length=16, choices=TurnRole.choices)
    action_mode = models.CharField(max_length=24, choices=ActionMode.choices)

    # Text & structured output (5-field vision card JSON)
    text = models.TextField(blank=True, default="")
    structured_output = models.JSONField(null=True, blank=True)

    # Media stored via Django STORAGES (local MEDIA_ROOT now, private S3 later)
    image = models.ImageField(upload_to="turns/images/%Y/%m/", null=True, blank=True)
    audio = models.FileField(upload_to="turns/audio/%Y/%m/", null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]
        indexes = [
            models.Index(fields=["thread", "created_at"]),
        ]

    def __str__(self) -> str:
        return f"[{self.role} | {self.action_mode}] {self.text[:40]}"
