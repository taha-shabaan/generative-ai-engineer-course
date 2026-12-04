"""Default settings package entrypoint selecting local or production profile."""

import os

_env = os.environ.get('ENV_ENVIRONMENT', 'local').strip().lower()
if _env in ('production', 'prod'):
    from .prod import *  # noqa: F401, F403
else:
    from .local import *  # noqa: F401, F403
