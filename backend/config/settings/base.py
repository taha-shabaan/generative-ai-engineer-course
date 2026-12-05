"""Shared Django base settings for the 9-Agent AI Hub."""

from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent.parent
load_dotenv(BASE_DIR / '.env')
load_dotenv(BASE_DIR.parent / '.env')

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'django.contrib.postgres',
    'corsheaders',
    'rest_framework',
    'agents',
]

MIDDLEWARE = [
    'corsheaders.middleware.CorsMiddleware',
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'agents.observability.CorrelationContextMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

CORS_ALLOW_CREDENTIALS = True
CORS_EXPOSE_HEADERS = ['X-Correlation-ID']
SESSION_COOKIE_SAMESITE = 'Lax'
CSRF_COOKIE_SAMESITE = 'Lax'

ROOT_URLCONF = 'config.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'config.wsgi.application'

AUTH_PASSWORD_VALIDATORS = [
    {
        'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator',
    },
]

LANGUAGE_CODE = 'en-us'
TIME_ZONE = 'UTC'
USE_I18N = True
USE_TZ = True

STATIC_URL = 'static/'
STATIC_ROOT = BASE_DIR / 'staticfiles'

MAILERS = {
    'default': {
        'BACKEND': 'django.core.mail.backends.console.EmailBackend',
    },
}

CELERY_ACCEPT_CONTENT = ['json']
CELERY_TASK_SERIALIZER = 'json'
CELERY_RESULT_SERIALIZER = 'json'
CELERY_TIMEZONE = 'UTC'
CELERY_BEAT_SCHEDULE = {
    'prune-stale-langgraph-checkpoints': {
        'task': 'agents.tasks.prune_stale_langgraph_checkpoints',
        'schedule': 24 * 60 * 60,
    },
    'cleanup-expired-guest-sandboxes': {
        'task': 'agents.tasks.cleanup_expired_guest_sandboxes',
        'schedule': 24 * 60 * 60,
    },
    'rollup-daily-usd-costs': {
        'task': 'agents.tasks.rollup_daily_usd_costs',
        'schedule': 24 * 60 * 60,
    },
    'sync-fx-rates': {
        'task': 'agents.tasks.sync_fx_rates',
        'schedule': 24 * 60 * 60,
    },
    'sweep-outbox-events': {
        'task': 'agents.tasks.sweep_outbox_events',
        'schedule': 15,
    },
    'prune-outbox-events': {
        'task': 'agents.tasks.prune_outbox_events',
        'schedule': 24 * 60 * 60,
    },
}

REST_FRAMEWORK = {
    'DEFAULT_THROTTLE_CLASSES': [
        'agents.throttling.VisitorBurstThrottle',
        'agents.throttling.VisitorSustainedThrottle',
    ],
    'DEFAULT_THROTTLE_RATES': {
        'visitor_burst': '30/min',
        'visitor_sustained': '300/hour',
    },
    'EXCEPTION_HANDLER': 'agents.throttling.custom_exception_handler',
}
