"""
Django settings for Client Beat project.
"""
import os
import sys
from pathlib import Path
import environ

BASE_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = BASE_DIR

env = environ.Env()
env.read_env(str(PROJECT_ROOT.parent / '.env'), overwrite=False)

SECRET_KEY = env('DJANGO_SECRET_KEY', default='dev-insecure-change-me-please-1234567890')
DEBUG = env.bool('DJANGO_DEBUG', default=True)
ALLOWED_HOSTS = env.list('DJANGO_ALLOWED_HOSTS', default=['*'])
if DEBUG:
    ALLOWED_HOSTS.extend(['testserver', 'localhost', '127.0.0.1', '0.0.0.0'])
ALLOWED_HOSTS = list(dict.fromkeys(ALLOWED_HOSTS))

sys.path.insert(0, str(BASE_DIR / 'apps'))

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'django.contrib.sites',
    'django.contrib.humanize',
    'rest_framework',
    'rest_framework.authtoken',
    'django_filters',
    'corsheaders',
    'django_htmx',
    'widget_tweaks',
    'django_celery_results',
    'django_celery_beat',
    'apps.accounts',
    'apps.geo',
    'apps.businesses',
    'apps.billing',
    'apps.encuestas',
    'apps.reputation',
    'apps.surveys',
    'apps.sentiment',
    'apps.pages',
    'apps.adminpanel',
    'apps.notifications',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'django.middleware.gzip.GZipMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'corsheaders.middleware.CorsMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
    'django_htmx.middleware.HtmxMiddleware',
    'apps.businesses.middleware.tenant.TenantMiddleware',
    'apps.billing.middleware.SubscriptionRequiredMiddleware',
]

ROOT_URLCONF = 'core.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / 'templates'],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
                'apps.pages.context_processors.client_empresa',
            ],
        },
    },
]

WSGI_APPLICATION = 'core.wsgi.application'
ASGI_APPLICATION = 'core.asgi.application'

AUTH_USER_MODEL = 'accounts.User'
AUTHENTICATION_BACKENDS = [
    'django.contrib.auth.backends.ModelBackend',
]

LOGIN_URL = '/accounts/login/'
LOGIN_REDIRECT_URL = '/dashboard/'
LOGOUT_REDIRECT_URL = '/'

DATABASES = {
    'default': env.db_url(
        'DATABASE_URL',
        default='sqlite:///db.sqlite3'
    )
}
DATABASES['default']['CONN_MAX_AGE'] = 600
if 'postgresql' in DATABASES['default'].get('ENGINE', ''):
    DATABASES['default']['DISABLE_SERVER_SIDE_CURSORS'] = True
    DATABASES['default']['OPTIONS'] = {
        'sslmode': 'require',
    }

AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator',
     'OPTIONS': {'min_length': 8}},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]

LANGUAGE_CODE = 'es-cl'
DEFAULT_CHARSET = 'utf-8'
TIME_ZONE = 'America/Santiago'
USE_I18N = True
USE_L10N = True
USE_TZ = True
DATE_FORMAT = 'd/m/Y'
SHORT_DATE_FORMAT = 'd/m/Y'
DATETIME_FORMAT = 'd/m/Y H:i'
DECIMAL_SEPARATOR = ','
THOUSAND_SEPARATOR = '.'
USE_THOUSAND_SEPARATOR = False

STATIC_URL = '/static/'
STATIC_ROOT = BASE_DIR / 'staticfiles'
STATICFILES_DIRS = [BASE_DIR / 'static']
STATICFILES_STORAGE = 'whitenoise.storage.CompressedManifestStaticFilesStorage'
WHITENOISE_MANIFEST_STRICT = False
WHITENOISE_MAX_AGE = 31536000

MEDIA_URL = '/media/'
MEDIA_ROOT = BASE_DIR / 'media'

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

REDIS_URL = env.str('REDIS_URL', default='').strip()
_redis_valido = bool(
    REDIS_URL
    and (REDIS_URL.startswith('redis://') or REDIS_URL.startswith('rediss://'))
    and 'your_' not in REDIS_URL
    and (not DEBUG or not REDIS_URL.startswith('redis://redis'))
)
CACHES = {
    "default": {
        "BACKEND": "django_redis.cache.RedisCache",
        "LOCATION": REDIS_URL,
        "OPTIONS": {
            "CLIENT_CLASS": "django_redis.client.DefaultClient",
            "SOCKET_CONNECT_TIMEOUT": 2,
            "SOCKET_TIMEOUT": 2,
            "IGNORE_EXCEPTIONS": True,
        },
        "KEY_PREFIX": "clientbeat",
    } if _redis_valido else {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
    }
}
SESSION_ENGINE = "django.contrib.sessions.backends.db"
SESSION_CACHE_ALIAS = "default"

CELERY_BROKER_URL = env('CELERY_BROKER_URL', default='redis://localhost:6379/0')
CELERY_RESULT_BACKEND = env('CELERY_RESULT_BACKEND', default='redis://localhost:6379/0')
CELERY_ACCEPT_CONTENT = ['application/json']
CELERY_TASK_SERIALIZER = 'json'
CELERY_RESULT_SERIALIZER = 'json'
CELERY_TIMEZONE = TIME_ZONE
CELERY_TASK_TRACK_STARTED = True
CELERY_TASK_TIME_LIMIT = 30 * 60
CELERY_BEAT_SCHEDULER = 'django_celery_beat.schedulers:DatabaseScheduler'
from celery.schedules import crontab
CELERY_BEAT_SCHEDULE = {
    'procesar-ciclos-vencidos-flow-diario': {
        'task': 'billing.procesar_ciclos_vencidos_diario',
        'schedule': crontab(hour=8, minute=30),
    },
    'enviar-avisos-previos-cobro-flow-diario': {
        'task': 'billing.enviar_avisos_previos_diario',
        'schedule': crontab(hour=9, minute=0),
    },
}

REST_FRAMEWORK = {
    'DEFAULT_AUTHENTICATION_CLASSES': [
        'rest_framework.authentication.SessionAuthentication',
        'rest_framework.authentication.TokenAuthentication',
    ],
    'DEFAULT_PERMISSION_CLASSES': [
        'rest_framework.permissions.IsAuthenticated',
    ],
    'DEFAULT_FILTER_BACKENDS': [
        'django_filters.rest_framework.DjangoFilterBackend',
        'rest_framework.filters.SearchFilter',
        'rest_framework.filters.OrderingFilter',
    ],
    'DEFAULT_PAGINATION_CLASS': 'rest_framework.pagination.PageNumberPagination',
    'PAGE_SIZE': 50,
}

CORS_ALLOWED_ORIGINS = [
    "http://localhost:3000",
    "http://localhost:8000",
    "http://127.0.0.1:8000",
    "https://clientbeat.cl",
    "https://www.clientbeat.cl",
]
CORS_ALLOW_CREDENTIALS = True
SECURE_REFERRER_POLICY = 'same-origin'

EMAIL_HOST = env('EMAIL_HOST', default='smtp.gmail.com')
EMAIL_PORT = env.int('EMAIL_PORT', default=587)
EMAIL_USE_TLS = env.bool('EMAIL_USE_TLS', default=True)
EMAIL_HOST_USER = env('EMAIL_HOST_USER', default='contactoclientbeat@gmail.com')
EMAIL_HOST_PASSWORD = env('EMAIL_HOST_PASSWORD', default='').replace(' ', '')
DEFAULT_FROM_EMAIL = env('DEFAULT_FROM_EMAIL', default='Client Beat <contactoclientbeat@gmail.com>')

# Si aún no se ha pegado la Contraseña de Aplicación real de Gmail, usa consola para no fallar;
# apenas se pegue la clave real en EMAIL_HOST_PASSWORD, usa SMTP en vivo automáticamente.
if not EMAIL_HOST_PASSWORD or EMAIL_HOST_PASSWORD.startswith(('your_', 'PEGA_AQUI')):
    EMAIL_BACKEND = 'django.core.mail.backends.console.EmailBackend'
else:
    EMAIL_BACKEND = env('EMAIL_BACKEND', default='django.core.mail.backends.smtp.EmailBackend')

FLOW_ENVIRONMENT = env('FLOW_ENVIRONMENT', default='sandbox').lower()
if FLOW_ENVIRONMENT == 'production':
    FLOW_API_KEY = env('FLOW_PROD_API_KEY', default=env('FLOW_API_KEY', default=''))
    FLOW_SECRET_KEY = env('FLOW_PROD_SECRET_KEY', default=env('FLOW_SECRET_KEY', default=''))
else:
    FLOW_API_KEY = env('FLOW_SANDBOX_API_KEY', default=env('FLOW_API_KEY', default=''))
    FLOW_SECRET_KEY = env('FLOW_SANDBOX_SECRET_KEY', default=env('FLOW_SECRET_KEY', default=''))

FLOW_WEBHOOK_SECRET = env('FLOW_WEBHOOK_SECRET', default='')
FLOW_DIAS_GRACIA_IMPAGO = env.int('FLOW_DIAS_GRACIA_IMPAGO', default=3)

# URL base centralizada: producción usa https://clientbeat.cl por defecto;
# localhost solo se utiliza como fallback en desarrollo (DEBUG=True).
_default_site_url = 'http://localhost:8000' if DEBUG else 'https://clientbeat.cl'
SITE_URL = (
    env('SITE_URL', default='')
    or env('BASE_URL', default='')
    or env('SITE_DOMAIN', default='')
    or _default_site_url
).strip().rstrip('/')
if not DEBUG and ('localhost' in SITE_URL or '127.0.0.1' in SITE_URL):
    SITE_URL = 'https://clientbeat.cl'
SITE_DOMAIN = SITE_URL  # Alias retrocompatible

CSRF_TRUSTED_ORIGINS = env.list(
    'CSRF_TRUSTED_ORIGINS',
    default=[
        'http://localhost:8000',
        'http://127.0.0.1:8000',
        'https://www.clientbeat.cl',
        'https://clientbeat.cl',
        'https://www.flow.cl',
        'https://sandbox.flow.cl',
    ]
)
for _origin in [
    'https://www.clientbeat.cl',
    'https://clientbeat.cl',
    'https://www.flow.cl',
    'https://sandbox.flow.cl',
]:
    if _origin not in CSRF_TRUSTED_ORIGINS:
        CSRF_TRUSTED_ORIGINS.append(_origin)
if SITE_URL and SITE_URL not in CSRF_TRUSTED_ORIGINS:
    CSRF_TRUSTED_ORIGINS.append(SITE_URL)

CSRF_FAILURE_VIEW = 'apps.accounts.views.csrf_failure_view'
CSRF_COOKIE_SAMESITE = 'Lax'
SESSION_COOKIE_SAMESITE = 'Lax'

GOOGLE_PLACES_API_KEY = env('GOOGLE_PLACES_API_KEY', default='')
USE_MOCK_GOOGLE_PLACES = env.bool('USE_MOCK_GOOGLE_PLACES', default=not bool(GOOGLE_PLACES_API_KEY))
GOOGLE_PLACES_USE_NEW_API = env.bool('GOOGLE_PLACES_USE_NEW_API', default=True)
GOOGLE_PLACES_RATE_LIMIT_PER_SECOND = env.float('GOOGLE_PLACES_RATE_LIMIT_PER_SECOND', default=1.0)
GOOGLE_PLACES_MAX_RETRIES = env.int('GOOGLE_PLACES_MAX_RETRIES', default=3)

EMPRESA = {
    'NOMBRE': env('EMPRESA_NOMBRE', default='Client Beat SpA'),
    'RUT': env('EMPRESA_RUT', default='77.607.311-3'),
    'DOMICILIO': env('EMPRESA_DOMICILIO', default='Asturias 790 E, Rancagua'),
    'CONTACTO': env('EMPRESA_CONTACTO', default='contactoclientbeat@gmail.com'),
    'SITIO_WEB': env('EMPRESA_SITIO_WEB', default='www.clientbeat.cl'),
}

SITE_ID = 1

LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'formatters': {
        'verbose': {
            'format': '{levelname} {asctime} {module} {message}',
            'style': '{',
        },
    },
    'handlers': {
        'console': {
            'class': 'logging.StreamHandler',
            'formatter': 'verbose',
        },
    },
    'loggers': {
        'django': {
            'handlers': ['console'],
            'level': 'INFO',
        },
        'clientbeat': {
            'handlers': ['console'],
            'level': 'DEBUG' if DEBUG else 'INFO',
        },
    },
}

SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
USE_X_FORWARDED_HOST = True
if not DEBUG:
    SECURE_SSL_REDIRECT = env.bool('DJANGO_SECURE_SSL_REDIRECT', default=True)
    SESSION_COOKIE_SECURE = env.bool('DJANGO_SECURE_SSL_REDIRECT', default=True)
    CSRF_COOKIE_SECURE = env.bool('DJANGO_SECURE_SSL_REDIRECT', default=True)
    SECURE_HSTS_SECONDS = 31536000 if env.bool('DJANGO_SECURE_SSL_REDIRECT', default=True) else 0
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_HSTS_PRELOAD = True
    SECURE_CONTENT_TYPE_NOSNIFF = True
