from django.contrib import admin

from agents.models import DeadLetterEvent, OutboxEvent, ThreadSummary


class _ReadOnlyModelAdmin(admin.ModelAdmin):
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(OutboxEvent)
class OutboxEventAdmin(_ReadOnlyModelAdmin):
    list_display = (
        'event_id',
        'event_type',
        'aggregate_type',
        'aggregate_id',
        'status',
        'id_correlation',
        'occurred_at',
        'dispatched_at',
    )
    list_filter = ('status', 'event_type', 'aggregate_type')
    search_fields = ('event_id', 'aggregate_id', 'id_correlation', 'event_type')
    readonly_fields = (
        'event_id',
        'event_type',
        'schema_version',
        'aggregate_type',
        'aggregate_id',
        'id_correlation',
        'payload',
        'occurred_at',
        'status',
        'locked_at',
        'dispatched_at',
        'created_at',
    )


@admin.register(DeadLetterEvent)
class DeadLetterEventAdmin(_ReadOnlyModelAdmin):
    list_display = (
        'id',
        'event_id',
        'consumer_name',
        'event_type',
        'error_class',
        'error_code',
        'status',
        'id_correlation',
        'created_at',
        'replayed_at',
    )
    list_filter = ('status', 'error_class', 'consumer_name', 'event_type')
    search_fields = ('id', 'event_id', 'consumer_name', 'event_type', 'id_correlation')
    readonly_fields = (
        'id',
        'event_id',
        'consumer_name',
        'event_type',
        'id_correlation',
        'error_class',
        'error_code',
        'error_message',
        'retry_count',
        'payload_snapshot',
        'status',
        'created_at',
        'replayed_at',
    )


@admin.register(ThreadSummary)
class ThreadSummaryAdmin(_ReadOnlyModelAdmin):
    list_display = (
        'thread_id',
        'owner',
        'agent_id',
        'title',
        'is_pinned',
        'turn_count',
        'last_aggregate_version',
        'updated_at',
    )
    list_filter = ('agent_id', 'is_pinned', 'is_title_custom')
    search_fields = ('thread_id', 'title', 'last_message_preview', 'owner__visitor_id', 'owner__email')
    readonly_fields = (
        'thread_id',
        'owner',
        'agent_id',
        'title',
        'is_title_custom',
        'is_pinned',
        'turn_count',
        'last_message_preview',
        'search_text',
        'search_vector',
        'last_aggregate_version',
        'last_occurred_at',
        'created_at',
        'updated_at',
    )

