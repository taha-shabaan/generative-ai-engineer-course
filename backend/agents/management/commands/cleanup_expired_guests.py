from datetime import timedelta

from django.core.management.base import BaseCommand
from django.db import connection, transaction
from django.utils import timezone

from agents.models import HubUser, Thread

DEFAULT_TTL_DAYS = 14
LANGGRAPH_CHECKPOINT_TABLES = ('checkpoints', 'checkpoint_blobs', 'checkpoint_writes')


class Command(BaseCommand):
    help = 'Purge Guest Sandbox HubUsers, Threads, Turns, and LangGraph checkpoints inactive for > 14 days.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--days',
            type=int,
            default=DEFAULT_TTL_DAYS,
            help='Inactivity threshold in days (default: 14).',
        )
        parser.add_argument(
            '--dry-run',
            action='store_true',
            help='Report counts without deleting any rows.',
        )

    def handle(self, *args, **options):
        days = options['days']
        dry_run = options['dry_run']
        cutoff = timezone.now() - timedelta(days=days)

        expired_users = HubUser.objects.filter(
            owner_type=HubUser.OWNER_PUBLIC,
            last_active_at__lt=cutoff,
        )
        expired_user_ids = list(expired_users.values_list('id', flat=True))
        if not expired_user_ids:
            self.stdout.write('No expired Guest Sandbox sessions found.')
            return

        expired_thread_ids = [
            str(tid)
            for tid in Thread.objects.filter(owner_id__in=expired_user_ids).values_list('thread_id', flat=True)
        ]

        if dry_run:
            self.stdout.write(
                f'[dry-run] Would delete {len(expired_user_ids)} guest user(s) and '
                f'{len(expired_thread_ids)} thread(s).'
            )
            return

        with transaction.atomic():
            if expired_thread_ids:
                with connection.cursor() as cursor:
                    for table in LANGGRAPH_CHECKPOINT_TABLES:
                        cursor.execute('SELECT to_regclass(%s)', [table])
                        if cursor.fetchone()[0] is not None:
                            cursor.execute(f'DELETE FROM {table} WHERE thread_id = ANY(%s)', [expired_thread_ids])

            deleted_count, _ = HubUser.objects.filter(id__in=expired_user_ids).delete()

        self.stdout.write(
            f'Purged {len(expired_user_ids)} expired guest user(s), '
            f'{len(expired_thread_ids)} thread(s) ({deleted_count} ORM row(s) total).'
        )
