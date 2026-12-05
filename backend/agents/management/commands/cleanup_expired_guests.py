import uuid

from django.core.management.base import BaseCommand

from agents.commands import CleanupExpiredGuestSandboxesCommand

DEFAULT_TTL_DAYS = 14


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

        result = CleanupExpiredGuestSandboxesCommand().execute(
            ttl_days=days,
            dry_run=dry_run,
            id_correlation=f'cli_{uuid.uuid4().hex[:12]}',
        )
        if result['deleted_users'] == 0:
            self.stdout.write('No expired Guest Sandbox sessions found.')
            return

        if dry_run:
            self.stdout.write(
                f'[dry-run] Would delete {result["deleted_users"]} guest user(s) and '
                f'{result["deleted_threads"]} thread(s).'
            )
            return

        self.stdout.write(
            f'Purged {result["deleted_users"]} expired guest user(s), '
            f'{result["deleted_threads"]} thread(s) ({result["cascade_rows"]} ORM row(s) total).'
        )
