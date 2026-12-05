"""Idempotent management command to initialize LangGraph PostgresSaver checkpoint tables."""

from django.core.management.base import BaseCommand, CommandError

from agents.llm_factory import _resolve_checkpoint_db_url
from ai_engine.checkpoint import build_checkpointer_from_url


class Command(BaseCommand):
    help = 'Create or verify LangGraph PostgresSaver checkpoint tables idempotently.'

    def handle(self, *args, **options):
        db_url = _resolve_checkpoint_db_url()
        if not db_url:
            raise CommandError('No PostgreSQL database URL configured for LangGraph checkpoints.')

        saver = build_checkpointer_from_url(db_url, setup=True)
        try:
            self.stdout.write('LangGraph checkpoints ready.')
        finally:
            conn = getattr(saver, 'conn', None)
            if conn is not None and hasattr(conn, 'close'):
                conn.close()
