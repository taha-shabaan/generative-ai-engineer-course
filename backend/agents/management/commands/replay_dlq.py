"""Replay failed DeadLetterEvent rows for targeted (event_id, consumer_name) recovery."""

from __future__ import annotations

import uuid

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from agents.events.bus import ConsumeStatus, consume_outbox_event, is_eager_event_bus
from agents.models import DeadLetterEvent


class Command(BaseCommand):
    help = 'Replay open DeadLetterEvent rows for only the failed (event_id, consumer_name).'

    def add_arguments(self, parser):
        parser.add_argument(
            '--id',
            dest='dlq_id',
            help='Replay a specific DeadLetterEvent UUID.',
        )
        parser.add_argument(
            '--consumer',
            dest='consumer_name',
            help='Replay open DeadLetterEvent rows for a specific consumer_name.',
        )
        parser.add_argument(
            '--event-type',
            dest='event_type',
            help='Replay open DeadLetterEvent rows for a specific event_type.',
        )
        parser.add_argument(
            '--all-open',
            action='store_true',
            help='Replay all open DeadLetterEvent rows.',
        )

    def handle(self, *args, **options):
        dlq_id = (options.get('dlq_id') or '').strip()
        consumer_name = (options.get('consumer_name') or '').strip()
        event_type = (options.get('event_type') or '').strip()
        all_open = bool(options.get('all_open'))

        if not any((dlq_id, consumer_name, event_type, all_open)):
            raise CommandError(
                'Specify at least one filter: --id, --consumer, --event-type, or --all-open.'
            )

        queryset = DeadLetterEvent.objects.filter(status=DeadLetterEvent.STATUS_OPEN)
        if dlq_id:
            try:
                parsed_dlq_id = uuid.UUID(dlq_id)
            except ValueError as exc:
                raise CommandError(f'Invalid --id UUID: {dlq_id}') from exc
            queryset = queryset.filter(id=parsed_dlq_id)
        if consumer_name:
            queryset = queryset.filter(consumer_name=consumer_name)
        if event_type:
            queryset = queryset.filter(event_type=event_type)

        rows = list(queryset.order_by('created_at'))
        if not rows:
            self.stdout.write('No matching open DeadLetterEvent rows found.')
            return

        from agents.tasks import consume_outbox_event_task

        replayed_count = 0
        failed_count = 0
        eager_mode = is_eager_event_bus()
        for row in rows:
            if eager_mode:
                status = consume_outbox_event(
                    event_id=row.event_id,
                    consumer_name=row.consumer_name,
                    eager=True,
                )
                if status in (ConsumeStatus.PROCESSED, ConsumeStatus.DUPLICATE):
                    row.status = DeadLetterEvent.STATUS_REPLAYED
                    row.replayed_at = timezone.now()
                    row.save(update_fields=['status', 'replayed_at'])
                    replayed_count += 1
                else:
                    failed_count += 1
            else:
                consume_outbox_event_task.delay(
                    event_id=str(row.event_id),
                    consumer_name=row.consumer_name,
                )
                row.status = DeadLetterEvent.STATUS_REPLAYED
                row.replayed_at = timezone.now()
                row.save(update_fields=['status', 'replayed_at'])
                replayed_count += 1

        self.stdout.write(
            f'Replayed {replayed_count} DeadLetterEvent row(s); {failed_count} failed.'
        )
