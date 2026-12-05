import ast
import os
from pathlib import Path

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


@register()
def check_ai_engine_no_django(app_configs, **kwargs):
    """Enforce ADR-0006 boundary: backend/ai_engine/ must never import Django."""
    ai_engine_dir = Path(settings.BASE_DIR) / 'ai_engine'
    if not ai_engine_dir.is_dir():
        return []

    errors = []
    for py_file in sorted(ai_engine_dir.rglob('*.py')):
        try:
            tree = ast.parse(py_file.read_text(encoding='utf-8'), filename=str(py_file))
        except SyntaxError:
            continue

        rel_path = py_file.relative_to(settings.BASE_DIR)
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name == 'django' or alias.name.startswith('django.'):
                        errors.append(
                            Error(
                                f'{rel_path}:{node.lineno} imports forbidden module "{alias.name}".',
                                hint='Keep backend/ai_engine/ free of Django imports; place ORM/Django adapters in backend/agents/.',
                                id='agents.E002',
                            )
                        )
            elif isinstance(node, ast.ImportFrom) and node.module:
                if node.module == 'django' or node.module.startswith('django.'):
                    errors.append(
                        Error(
                            f'{rel_path}:{node.lineno} imports from forbidden module "{node.module}".',
                            hint='Keep backend/ai_engine/ free of Django imports; place ORM/Django adapters in backend/agents/.',
                            id='agents.E002',
                        )
                    )
    return errors
