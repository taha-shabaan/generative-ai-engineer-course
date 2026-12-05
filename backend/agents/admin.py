from django.contrib import admin

from agents.models import DeadLetterEvent, OutboxEvent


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
