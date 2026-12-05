"""Release pre-deploy command running Django migrations and LangGraph checkpoint setup."""

from django.core.management import call_command
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = 'Run release pre-deploy steps: migrate --noinput and setup_agent_checkpoints.'

    def handle(self, *args, **options):
        self.stdout.write('Running database migrations...')
        call_command('migrate', interactive=False, stdout=self.stdout, stderr=self.stderr)

        self.stdout.write('Setting up LangGraph checkpoints...')
        call_command('setup_agent_checkpoints', stdout=self.stdout, stderr=self.stderr)

        self.stdout.write('Pre-deploy completed.')
