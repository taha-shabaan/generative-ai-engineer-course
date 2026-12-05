"""Management command to rebuild ThreadSummary read models from write tables."""

from django.core.management.base import BaseCommand

from agents.queries.thread_summary import rebuild_thread_summaries


class Command(BaseCommand):
    help = 'Rebuild ThreadSummary read models from Thread and Turn write tables.'

    def handle(self, *args, **options):
        counts = rebuild_thread_summaries()
        self.stdout.write(
            self.style.SUCCESS(
                f"Rebuilt {counts['rebuilt']} ThreadSummary record(s); pruned {counts['deleted']} stale record(s)."
            )
        )
