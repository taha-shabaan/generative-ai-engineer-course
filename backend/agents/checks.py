import os

from django.conf import settings
from django.core.checks import Error, register


@register()
def check_no_sqlite_database(app_configs, **kwargs):
    """Reject sqlite3 databases per ADR-0002 unless explicitly opted in for isolated unit tests."""
    if os.environ.get('ENV_ALLOW_SQLITE_FOR_TESTS', '').lower() in ('1', 'true', 'yes'):
        return []

    errors = []
    for alias, db_config in getattr(settings, 'DATABASES', {}).items():
        engine = str(db_config.get('ENGINE', '')).lower()
        if 'sqlite' in engine:
            errors.append(
                Error(
                    f'Database alias "{alias}" uses forbidden SQLite engine "{engine}".',
                    hint='Configure ENV_DATABASE_URL for PostgreSQL per docs/adr/0002-supabase-postgres-persistence.md.',
                    id='agents.E001',
                )
            )
    return errors
