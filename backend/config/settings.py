import os
import secrets
from datetime import timedelta
from email.utils import parseaddr
from pathlib import Path
from urllib.parse import urlsplit

from corsheaders.defaults import default_headers
from django.core.exceptions import ImproperlyConfigured, ValidationError
from django.core.validators import validate_email
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent

# Always load .env without overriding variables injected by aaPanel/systemd
load_dotenv(BASE_DIR / '.env', override=False)

RAZORPAY_KEY_ID = os.getenv("RAZORPAY_KEY_ID", "").strip()
RAZORPAY_KEY_SECRET = os.getenv("RAZORPAY_KEY_SECRET", "").strip()
RAZORPAY_WEBHOOK_SECRET = os.getenv("RAZORPAY_WEBHOOK_SECRET", "").strip()


def env_bool(name, default):
    value = os.getenv(name)
    if value is None:
        return default
    normalized = value.strip().lower()
    if normalized in {'1', 'true', 'yes', 'on'}:
        return True
    if normalized in {'0', 'false', 'no', 'off'}:
        return False
    raise ImproperlyConfigured(f'{name} must be a boolean value.')


def env_int(name, default, *, minimum=None, maximum=None):
    value = os.getenv(name)
    if value is None:
        return default
    try:
        parsed = int(value)
    except ValueError as error:
        raise ImproperlyConfigured(f'{name} must be an integer.') from error
    if minimum is not None and parsed < minimum:
        raise ImproperlyConfigured(f'{name} must be at least {minimum}.')
    if maximum is not None and parsed > maximum:
        raise ImproperlyConfigured(f'{name} must be no greater than {maximum}.')
    return parsed


def env_list(name, default=()):
    value = os.getenv(name)
    if value is None:
        return list(default)
    return [entry.strip() for entry in value.split(',') if entry.strip()]


APP_ENV = os.getenv('APP_ENV', 'development').strip().lower()
if APP_ENV not in {'development', 'production'}:
    raise ImproperlyConfigured('APP_ENV must be development or production.')


def frontend_origin(name, default):
    value = os.getenv(name, default).strip().rstrip('/')
    try:
        parsed = urlsplit(value)
        parsed.port
    except ValueError as error:
        raise ImproperlyConfigured(f'{name} must be a valid origin.') from error
    expected_scheme = 'https' if APP_ENV == 'production' else 'http'
    if (
        parsed.scheme != expected_scheme
        or not parsed.netloc
        or parsed.path not in ('', '/')
        or parsed.query
        or parsed.fragment
        or parsed.username
        or parsed.password
    ):
        raise ImproperlyConfigured(
            f'{name} must be an {expected_scheme.upper()} origin without a path.'
        )
    return value


if APP_ENV == 'production' and os.getenv('DJANGO_DEBUG') is None:
    raise ImproperlyConfigured('DJANGO_DEBUG=False must be explicitly configured in production.')
DEBUG = env_bool('DJANGO_DEBUG', env_bool('DEBUG', True)) if APP_ENV == 'development' else env_bool(
    'DJANGO_DEBUG',
    False,
)
if APP_ENV == 'production' and DEBUG:
    raise ImproperlyConfigured('DJANGO_DEBUG must be False in production.')

configured_secret_key = os.getenv('DJANGO_SECRET_KEY', '').strip()
if APP_ENV == 'production' and (
    len(configured_secret_key) < 50
    or configured_secret_key.lower().startswith(('change-me', 'replace-me', 'your-'))
):
    raise ImproperlyConfigured('Set a unique DJANGO_SECRET_KEY of at least 50 characters in production.')
SECRET_KEY = configured_secret_key or secrets.token_urlsafe(50)


# Production Razorpay live-mode safeguard (opt-in: never silently switches modes)
RAZORPAY_LIVE_MODE_REQUIRED = env_bool('RAZORPAY_LIVE_MODE_REQUIRED', False)
if APP_ENV == 'production' and RAZORPAY_LIVE_MODE_REQUIRED:
    if not (RAZORPAY_KEY_ID and RAZORPAY_KEY_SECRET and RAZORPAY_WEBHOOK_SECRET):
        raise ImproperlyConfigured(
            'RAZORPAY_LIVE_MODE_REQUIRED=True requires RAZORPAY_KEY_ID, '
            'RAZORPAY_KEY_SECRET, and RAZORPAY_WEBHOOK_SECRET.'
        )
    if not RAZORPAY_KEY_ID.startswith('rzp_live_'):
        raise ImproperlyConfigured(
            'RAZORPAY_LIVE_MODE_REQUIRED=True rejects non-live Razorpay keys (expected rzp_live_ prefix).'
        )

ALLOWED_HOSTS = list(dict.fromkeys([
    *env_list(
        'DJANGO_ALLOWED_HOSTS',
        ['127.0.0.1', 'localhost', '.ngrok-free.dev'] if APP_ENV == 'development' else [],
    ),
    *(['.trycloudflare.com'] if APP_ENV == 'development' else []),
]))
if APP_ENV == 'production' and (
    not ALLOWED_HOSTS or any('*' in host for host in ALLOWED_HOSTS)
):
    raise ImproperlyConfigured(
        'Set explicit DJANGO_ALLOWED_HOSTS values; wildcards are not permitted in production.'
    )

if APP_ENV == 'production':
    ADMIN_JWT_SIGNING_KEY = os.getenv('ADMIN_JWT_SIGNING_KEY', '').strip()
    if len(ADMIN_JWT_SIGNING_KEY) < 50 or ADMIN_JWT_SIGNING_KEY == configured_secret_key:
        raise ImproperlyConfigured(
            'Set a separate ADMIN_JWT_SIGNING_KEY of at least 50 characters in production.'
        )
else:
    ADMIN_JWT_SIGNING_KEY = (
        os.getenv('ADMIN_JWT_SIGNING_KEY', '').strip()
        or f'{SECRET_KEY}:admin-development-only'
    )
ADMIN_ACCESS_TOKEN_LIFETIME_MINUTES = env_int(
    'ADMIN_ACCESS_TOKEN_LIFETIME_MINUTES',
    90,
    minimum=5,
    maximum=240,
)

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'rest_framework',
    'rest_framework_simplejwt',
    'rest_framework_simplejwt.token_blacklist',
    'corsheaders',
    'apps.accounts',
    'apps.products',
    'apps.merchandise',
    'apps.orders',
    'apps.admin_auth',
    'apps.inventory',
    'apps.payments',
    'apps.promotions',
    'apps.notifications',
    'apps.undo',
    'apps.site_content',
    'apps.backups',
    'apps.recycle_bin',
    'apps.monitoring',
]

MIDDLEWARE = [
    'corsheaders.middleware.CorsMiddleware',
    'django.middleware.security.SecurityMiddleware',
    'django.middleware.gzip.GZipMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
    'utils.rate_limiting.middleware.TokenBucketHeaderMiddleware',
    'apps.monitoring.middleware.MonitoringMetricsMiddleware',
]

ROOT_URLCONF = 'config.urls'
TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]
WSGI_APPLICATION = 'config.wsgi.application'
ASGI_APPLICATION = 'config.asgi.application'

database_defaults = {
    'POSTGRES_DB': 'bengali_poster_db' if APP_ENV == 'development' else '',
    'POSTGRES_USER': 'postgres' if APP_ENV == 'development' else '',
    'POSTGRES_PASSWORD': '',
    'POSTGRES_HOST': '127.0.0.1' if APP_ENV == 'development' else '',
    'POSTGRES_PORT': '5432' if APP_ENV == 'development' else '',
}
database_values = {
    name: os.getenv(name, default).strip()
    for name, default in database_defaults.items()
}
if APP_ENV == 'production':
    missing_database_settings = [
        name for name, value in database_values.items() if not value
    ]
    if missing_database_settings:
        raise ImproperlyConfigured(
            'Set production database variables: ' + ', '.join(missing_database_settings)
        )
database_port = env_int(
    'POSTGRES_PORT',
    5432,
    minimum=1,
    maximum=65535,
)
POSTGRES_SSLMODE = os.getenv(
    'POSTGRES_SSLMODE',
    'require' if APP_ENV == 'production' else 'prefer',
).strip().lower()
if POSTGRES_SSLMODE not in {'disable', 'allow', 'prefer', 'require', 'verify-ca', 'verify-full'}:
    raise ImproperlyConfigured('POSTGRES_SSLMODE is invalid.')
if APP_ENV == 'production' and POSTGRES_SSLMODE in {'disable', 'allow', 'prefer'}:
    raise ImproperlyConfigured('Production PostgreSQL connections must use TLS.')
POSTGRES_SSLROOTCERT = os.getenv('POSTGRES_SSLROOTCERT', '').strip()
if POSTGRES_SSLMODE in {'verify-ca', 'verify-full'} and not POSTGRES_SSLROOTCERT:
    raise ImproperlyConfigured(
        'POSTGRES_SSLROOTCERT is required when PostgreSQL certificate verification is enabled.'
    )
if POSTGRES_SSLROOTCERT and (
    not Path(POSTGRES_SSLROOTCERT).is_file()
    or not os.access(POSTGRES_SSLROOTCERT, os.R_OK)
):
    raise ImproperlyConfigured('POSTGRES_SSLROOTCERT must point to a readable CA certificate file.')
DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.postgresql',
        'NAME': database_values['POSTGRES_DB'],
        'USER': database_values['POSTGRES_USER'],
        'PASSWORD': database_values['POSTGRES_PASSWORD'],
        'HOST': database_values['POSTGRES_HOST'],
        'PORT': database_port,
        'CONN_MAX_AGE': env_int(
            'POSTGRES_CONN_MAX_AGE',
            60 if APP_ENV == 'production' else 0,
            minimum=0,
            maximum=3600,
        ),
        'OPTIONS': {
            'connect_timeout': env_int('POSTGRES_CONNECT_TIMEOUT', 5, minimum=1, maximum=60),
            'sslmode': POSTGRES_SSLMODE,
            **({'sslrootcert': POSTGRES_SSLROOTCERT} if POSTGRES_SSLROOTCERT else {}),
        },
    }
}

MONGO_URI = os.getenv(
    'MONGO_URI',
    'mongodb://127.0.0.1:27017/' if APP_ENV == 'development' else '',
).strip()
MONGO_DB_NAME = os.getenv('MONGO_DB_NAME', 'admin_portal_db').strip()
MONGO_TLS = APP_ENV == 'production'
if APP_ENV == 'production' and not MONGO_DB_NAME:
    raise ImproperlyConfigured('MONGO_DB_NAME is required in production.')
if APP_ENV == 'production' and not MONGO_URI:
    raise ImproperlyConfigured('MONGO_URI is required in production.')
mongo_uri_parts = urlsplit(MONGO_URI)
if mongo_uri_parts.scheme not in {'mongodb', 'mongodb+srv'} or not mongo_uri_parts.netloc:
    raise ImproperlyConfigured('MONGO_URI must be a valid MongoDB connection URI.')
MONGO_CONNECT_TIMEOUT_MS = env_int(
    'MONGO_CONNECT_TIMEOUT_MS',
    5000,
    minimum=100,
    maximum=60000,
)

AUTH_USER_MODEL = 'accounts.User'
REST_FRAMEWORK = {
    'DEFAULT_AUTHENTICATION_CLASSES': (
        'apps.accounts.token_security.PasswordVersionJWTAuthentication',
    ),
    'DEFAULT_PERMISSION_CLASSES': (
        'rest_framework.permissions.IsAuthenticated',
    ),
    'DEFAULT_THROTTLE_RATES': {
        'customer_login_ip': '10/minute',
        'customer_login_identifier': '5/hour',
        'customer_registration': os.getenv(
            'CUSTOMER_REGISTRATION_THROTTLE_RATE',
            '20/hour' if APP_ENV == 'production' else '60/hour',
        ).strip(),
        'customer_token_refresh': '60/hour',
        'customer_logout': '30/hour',
        'checkout_user': '20/hour',
        'admin_login_ip': '5/minute',
        'admin_login_hour': '20/hour',
        'admin_login_identifier': '10/hour',
        'admin_captcha_ip': '20/minute',
        'password_reset_ip': '10/hour',
        'password_reset_email': '3/hour',
        'password_reset_confirm': '10/hour',
    },
}
if env_bool('DJANGO_TRUST_PROXY_CLIENT_IP', False):
    if APP_ENV != 'production':
        raise ImproperlyConfigured('Trusted proxy client IPs are only configurable in production.')
    REST_FRAMEWORK['NUM_PROXIES'] = 1
SIMPLE_JWT = {
    'ACCESS_TOKEN_LIFETIME': timedelta(minutes=15),
    'REFRESH_TOKEN_LIFETIME': timedelta(days=7),
    'ROTATE_REFRESH_TOKENS': True,
    'BLACKLIST_AFTER_ROTATION': True,
    'SIGNING_KEY': SECRET_KEY,
}

REDIS_URL = os.getenv('REDIS_URL', '').strip()
if REDIS_URL:
    CACHES = {
        'default': {
            'BACKEND': 'django.core.cache.backends.redis.RedisCache',
            'LOCATION': REDIS_URL,
            'TIMEOUT': env_int('CACHE_DEFAULT_TIMEOUT', 300, minimum=10, maximum=86400),
            'KEY_PREFIX': 'peekpage',
        },
    }
else:
    CACHES = {
        'default': {
            'BACKEND': (
                'django.core.cache.backends.db.DatabaseCache'
                if APP_ENV == 'production'
                else 'django.core.cache.backends.locmem.LocMemCache'
            ),
            'LOCATION': 'django_cache' if APP_ENV == 'production' else 'peekpage-local',
            'TIMEOUT': 600,
            'OPTIONS': {'MAX_ENTRIES': 50000},
        },
    }

AUTH_PASSWORD_VALIDATORS = [
    {
        'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator',
        'OPTIONS': {'min_length': 6},
    },
    {
        'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator',
    },
]

PASSWORD_RESET_TIMEOUT = env_int('PASSWORD_RESET_TIMEOUT', 1800, minimum=60, maximum=86400)
LOW_STOCK_THRESHOLD = env_int('LOW_STOCK_THRESHOLD', 5, minimum=0)
MAX_PRODUCT_IMAGE_BYTES = env_int(
    'MAX_PRODUCT_IMAGE_BYTES',
    10 * 1024 * 1024,
    minimum=1024,
    maximum=50 * 1024 * 1024,
)
MAX_PRODUCT_IMAGE_PIXELS = env_int(
    'MAX_PRODUCT_IMAGE_PIXELS',
    40_000_000,
    minimum=1_000_000,
    maximum=100_000_000,
)

CUSTOMER_FRONTEND_URL = frontend_origin(
    'CUSTOMER_FRONTEND_URL',
    'http://localhost:5173' if APP_ENV == 'development' else '',
)
ADMIN_FRONTEND_URL = frontend_origin(
    'ADMIN_FRONTEND_URL',
    'http://localhost:5174' if APP_ENV == 'development' else '',
)
if APP_ENV == 'production' and (
    not os.getenv('CUSTOMER_FRONTEND_URL') or not os.getenv('ADMIN_FRONTEND_URL')
):
    raise ImproperlyConfigured(
        'CUSTOMER_FRONTEND_URL and ADMIN_FRONTEND_URL must be set in production.'
    )

LOCAL_DEV_ORIGINS = [
    'http://localhost:5173',
    'http://127.0.0.1:5173',
    'http://localhost:5174',
    'http://127.0.0.1:5174',
] if APP_ENV == 'development' else []

CORS_ALLOWED_ORIGINS = list(dict.fromkeys([
    CUSTOMER_FRONTEND_URL,
    ADMIN_FRONTEND_URL,
    *LOCAL_DEV_ORIGINS,
    *env_list('EXTRA_CORS_ALLOWED_ORIGINS', []),
]))
CORS_ALLOW_ALL_ORIGINS = False
CORS_ALLOW_CREDENTIALS = True
CORS_ALLOW_HEADERS = list(dict.fromkeys([
    *default_headers,
    'authorization',
    'content-type',
    'x-csrftoken',
    'idempotency-key',
]))
CORS_EXPOSE_HEADERS = [
    'X-Low-Stock-Threshold',
    'Retry-After',
    'X-RateLimit-Limit',
    'X-RateLimit-Remaining',
]
CSRF_TRUSTED_ORIGINS = list(dict.fromkeys([
    *CORS_ALLOWED_ORIGINS,
    *env_list('EXTRA_CSRF_TRUSTED_ORIGINS', []),
]))

EMAIL_BACKEND = os.getenv(
    'EMAIL_BACKEND',
    'django.core.mail.backends.console.EmailBackend'
    if APP_ENV == 'development'
    else 'django.core.mail.backends.smtp.EmailBackend',
).strip()
if APP_ENV == 'production' and EMAIL_BACKEND != 'django.core.mail.backends.smtp.EmailBackend':
    raise ImproperlyConfigured('Production must use the SMTP email backend.')
if EMAIL_BACKEND == 'django.core.mail.backends.console.EmailBackend' and APP_ENV != 'development':
    raise ImproperlyConfigured('The console email backend is only permitted in development.')
EMAIL_HOST = os.getenv(
    'EMAIL_HOST',
    'localhost' if APP_ENV == 'development' else '',
).strip()
EMAIL_PORT = env_int('EMAIL_PORT', 587, minimum=1, maximum=65535)
EMAIL_HOST_USER = os.getenv('EMAIL_HOST_USER', '').strip()
EMAIL_HOST_PASSWORD = os.getenv('EMAIL_HOST_PASSWORD', '')
EMAIL_USE_TLS = env_bool('EMAIL_USE_TLS', True)
EMAIL_USE_SSL = env_bool('EMAIL_USE_SSL', False)
EMAIL_TIMEOUT = env_int('EMAIL_TIMEOUT', 10, minimum=1, maximum=120)
DEFAULT_FROM_EMAIL = os.getenv(
    'DEFAULT_FROM_EMAIL',
    'no-reply@peekpage.local' if APP_ENV == 'development' else '',
).strip()
if EMAIL_USE_TLS and EMAIL_USE_SSL:
    raise ImproperlyConfigured('EMAIL_USE_TLS and EMAIL_USE_SSL cannot both be enabled.')
if APP_ENV == 'production' and not all(
    (EMAIL_HOST, EMAIL_HOST_USER, EMAIL_HOST_PASSWORD, DEFAULT_FROM_EMAIL)
):
    raise ImproperlyConfigured(
        'Production SMTP requires EMAIL_HOST, EMAIL_HOST_USER, EMAIL_HOST_PASSWORD, and DEFAULT_FROM_EMAIL.'
    )
if APP_ENV == 'production' and not (EMAIL_USE_TLS or EMAIL_USE_SSL):
    raise ImproperlyConfigured('Production SMTP must use TLS or SSL.')
if APP_ENV == 'production':
    try:
        smtp_host = urlsplit(f'//{EMAIL_HOST}')
        smtp_host.port
    except ValueError as error:
        raise ImproperlyConfigured('EMAIL_HOST must be a hostname without a port.') from error
    if not smtp_host.hostname or smtp_host.path or smtp_host.port is not None:
        raise ImproperlyConfigured('EMAIL_HOST must be a hostname without a port.')
    sender_address = parseaddr(DEFAULT_FROM_EMAIL)[1]
    try:
        validate_email(sender_address)
    except ValidationError as error:
        raise ImproperlyConfigured('DEFAULT_FROM_EMAIL must contain a valid sender address.') from error

SECURE_SSL_REDIRECT = env_bool('SECURE_SSL_REDIRECT', APP_ENV == 'production')
SESSION_COOKIE_SECURE = env_bool('SESSION_COOKIE_SECURE', APP_ENV == 'production')
CSRF_COOKIE_SECURE = env_bool('CSRF_COOKIE_SECURE', APP_ENV == 'production')
SESSION_COOKIE_SAMESITE = 'Lax'
CSRF_COOKIE_SAMESITE = 'Lax'
CSRF_COOKIE_HTTPONLY = True
SECURE_HSTS_SECONDS = env_int(
    'DJANGO_HSTS_SECONDS',
    300 if APP_ENV == 'production' else 0,
    minimum=0,
    maximum=31536000,
)
SECURE_HSTS_INCLUDE_SUBDOMAINS = env_bool('DJANGO_HSTS_INCLUDE_SUBDOMAINS', False)
SECURE_HSTS_PRELOAD = env_bool('DJANGO_HSTS_PRELOAD', False)
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = 'DENY'
SECURE_REFERRER_POLICY = 'no-referrer'
SECURE_CROSS_ORIGIN_OPENER_POLICY = 'same-origin'
USE_X_FORWARDED_HOST = False
if env_bool('DJANGO_TRUST_PROXY_SSL_HEADER', False):
    if APP_ENV != 'production':
        raise ImproperlyConfigured('Trusted proxy SSL headers are only configurable in production.')
    SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')

LOG_LEVEL = os.getenv(
    'DJANGO_LOG_LEVEL',
    'INFO' if APP_ENV == 'production' else 'DEBUG',
).upper()
if LOG_LEVEL not in {'DEBUG', 'INFO', 'WARNING', 'ERROR', 'CRITICAL'}:
    raise ImproperlyConfigured('DJANGO_LOG_LEVEL is invalid.')
LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'formatters': {
        'console': {
            'format': '%(asctime)s %(levelname)s %(name)s %(message)s',
        },
    },
    'handlers': {
        'console': {
            'class': 'logging.StreamHandler',
            'formatter': 'console',
        },
    },
    'root': {
        'handlers': ['console'],
        'level': LOG_LEVEL,
    },
}

LANGUAGE_CODE = 'en-us'
TIME_ZONE = 'Asia/Kolkata'
USE_I18N = True
USE_TZ = True

STATIC_URL = '/static/'
STATIC_ROOT = BASE_DIR / 'staticfiles'
MEDIA_URL = '/media/'
MEDIA_ROOT = BASE_DIR / 'media'
if APP_ENV == 'production':
    STORAGES = {
        'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
        'staticfiles': {
            'BACKEND': 'whitenoise.storage.CompressedStaticFilesStorage',
        },
    }
DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'