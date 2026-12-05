"""Idempotent deploy data migration backfilling ThreadSummary for all existing Threads."""

from django.db import migrations

from agents.queries.thread_summary import rebuild_thread_summaries


def backfill_thread_summaries(apps, schema_editor):
    Thread = apps.get_model('agents', 'Thread')
    Turn = apps.get_model('agents', 'Turn')
    ThreadSummary = apps.get_model('agents', 'ThreadSummary')
    rebuild_thread_summaries(
        summary_model=ThreadSummary,
        thread_model=Thread,
        turn_model=Turn,
    )


def noop_reverse(apps, schema_editor):
    """Reverse is a no-op; ThreadSummary table drop handles teardown."""


class Migration(migrations.Migration):
    dependencies = [
        ('agents', '0011_thread_aggregate_version_threadsummary'),
    ]

    operations = [
        migrations.RunPython(backfill_thread_summaries, reverse_code=noop_reverse),
    ]
