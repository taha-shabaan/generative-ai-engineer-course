# assistant/admin.py
from django.contrib import admin

from assistant.models import ConversationThread, Turn


@admin.register(ConversationThread)
class ConversationThreadAdmin(admin.ModelAdmin):
    list_display = ("id", "title", "session_key", "updated_at")
    search_fields = ("title", "session_key")


@admin.register(Turn)
class TurnAdmin(admin.ModelAdmin):
    list_display = ("id", "thread", "role", "action_mode", "created_at")
    list_filter = ("role", "action_mode")
