import os
from datetime import timedelta
from pathlib import Path

import dj_database_url
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent

load_dotenv(BASE_DIR / '.env')

SECRET_KEY = os.getenv(
    'DJANGO_SECRET_KEY',
    'django-insecure-change-me-in-production-purse-time-api',
)

DEBUG = os.getenv('DJANGO_DEBUG', 'true').lower() in ('1', 'true', 'yes')

ALLOWED_HOSTS = [
    host.strip()
    for host in os.getenv('DJANGO_ALLOWED_HOSTS', 'localhost,127.0.0.1').split(',')
    if host.strip()
]

PUBLIC_API_BASE_URL = os.getenv('PUBLIC_API_BASE_URL', 'http://127.0.0.1:8000').rstrip('/')
SHOWROOM_INQUIRY_EMAIL = os.getenv('SHOWROOM_INQUIRY_EMAIL', 'showroom@pursetime.example.com')

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    # Third-party
    'corsheaders',
    'rest_framework',
    'rest_framework_simplejwt',
    'rest_framework_simplejwt.token_blacklist',
    'drf_spectacular',
    'strawberry_django',
    # Local domain apps
    'apps.accounts',
    'apps.catalog',
    'apps.cms',
    'apps.site_config',
    'apps.inquiries',
    'apps.media_library',
    'apps.analytics',
    'apps.graphql_api',
]

AUTH_USER_MODEL = 'accounts.User'

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'corsheaders.middleware.CorsMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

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


# Database — PostgreSQL via DATABASE_URL
DATABASE_URL = os.getenv(
    'DATABASE_URL',
    'postgresql://postgres:admin@localhost:5432/purse_time_api',
)
DATABASES = {
    'default': dj_database_url.parse(
        DATABASE_URL,
        conn_max_age=600,
        conn_health_checks=True,
    )
}


AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator'},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]

LANGUAGE_CODE = 'en-us'
TIME_ZONE = 'UTC'
USE_I18N = True
USE_TZ = True


# Static & Media Storage (Local dev or AWS S3 / S3-compatible CDN)
STATIC_URL = '/static/'
STATIC_ROOT = BASE_DIR / 'staticfiles'

MEDIA_URL = '/media/'
MEDIA_ROOT = BASE_DIR / 'media'
FILE_UPLOAD_MAX_MEMORY_SIZE = 10 * 1024 * 1024

STORAGE_BACKEND = os.getenv('STORAGE_BACKEND', 'local').strip().lower()
STORAGE_PRESIGN_EXPIRES_SECONDS = int(os.getenv('STORAGE_PRESIGN_EXPIRES_SECONDS', '900'))

_raw_s3_custom_domain = os.getenv('AWS_S3_CUSTOM_DOMAIN', '').strip()
AWS_S3_CUSTOM_DOMAIN = (
    _raw_s3_custom_domain.removeprefix('https://').removeprefix('http://').rstrip('/')
    or None
)
_s3_endpoint_url = os.getenv('AWS_S3_ENDPOINT_URL', '').strip() or None
_s3_region_default = 'auto' if _s3_endpoint_url else 'us-east-1'
_s3_querystring_auth = os.getenv('AWS_QUERYSTRING_AUTH', 'false').strip().lower() in ('1', 'true', 'yes')
_s3_cache_control = os.getenv(
    'AWS_S3_OBJECT_CACHE_CONTROL',
    'public, max-age=31536000, immutable',
).strip()

if STORAGE_BACKEND == 's3':
    STORAGES = {
        'default': {
            'BACKEND': 'storages.backends.s3.S3Storage',
            'OPTIONS': {
                'bucket_name': os.getenv('AWS_STORAGE_BUCKET_NAME', '').strip(),
                'endpoint_url': _s3_endpoint_url,
                'region_name': os.getenv('AWS_S3_REGION_NAME', _s3_region_default).strip(),
                'access_key': os.getenv('AWS_ACCESS_KEY_ID', '').strip() or None,
                'secret_key': os.getenv('AWS_SECRET_ACCESS_KEY', '').strip() or None,
                'custom_domain': AWS_S3_CUSTOM_DOMAIN,
                'location': os.getenv('AWS_S3_LOCATION', '').strip('/'),
                'url_protocol': os.getenv('AWS_S3_URL_PROTOCOL', 'https:').strip(),
                'signature_version': 's3v4',
                'default_acl': None,
                'file_overwrite': False,
                'querystring_auth': _s3_querystring_auth,
                'object_parameters': {
                    'CacheControl': _s3_cache_control,
                },
            },
        },
        'staticfiles': {
            'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage',
        },
    }
else:
    STORAGES = {
        'default': {
            'BACKEND': 'django.core.files.storage.FileSystemStorage',
        },
        'staticfiles': {
            'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage',
        },
    }


# CORS (separate storefront & admin SPA origins)
CORS_ALLOWED_ORIGINS = [
    origin.strip()
    for origin in os.getenv(
        'CORS_ALLOWED_ORIGINS',
        'http://localhost:5173,http://127.0.0.1:5173,http://localhost:4173,http://127.0.0.1:4173',
    ).split(',')
    if origin.strip()
]
CORS_ALLOW_CREDENTIALS = True


# Preserve nested JSONB frontend keys verbatim inside camelCase renderer/parser
JSONB_PASSTHROUGH_FIELDS = (
    'content',
    'settings',
    'seo_metadata',
    'overrides',
    'custom_scripts',
    'data_source',
    'default_config',
    'configuration_schema',
    'page_snapshot',
    'data',
    'gallery',
    'matched_params',
)


# Django REST Framework
REST_FRAMEWORK = {
    'DEFAULT_AUTHENTICATION_CLASSES': [
        'rest_framework_simplejwt.authentication.JWTAuthentication',
        'rest_framework.authentication.SessionAuthentication',
    ],
    'DEFAULT_RENDERER_CLASSES': [
        'djangorestframework_camel_case.render.CamelCaseJSONRenderer',
        *(
            ['djangorestframework_camel_case.render.CamelCaseBrowsableAPIRenderer']
            if DEBUG
            else []
        ),
    ],
    'DEFAULT_PARSER_CLASSES': [
        'djangorestframework_camel_case.parser.CamelCaseJSONParser',
        'djangorestframework_camel_case.parser.CamelCaseFormParser',
        'djangorestframework_camel_case.parser.CamelCaseMultiPartParser',
    ],
    'JSON_UNDERSCOREIZE': {
        'no_underscore_before_number': True,
        'ignore_fields': JSONB_PASSTHROUGH_FIELDS,
    },
    'DEFAULT_SCHEMA_CLASS': 'drf_spectacular.openapi.AutoSchema',
    'DEFAULT_THROTTLE_RATES': {
        'inquiries': '15/hour',
        'track': '120/minute',
    },
}


# SimpleJWT
SIMPLE_JWT = {
    'ACCESS_TOKEN_LIFETIME': timedelta(hours=2),
    'REFRESH_TOKEN_LIFETIME': timedelta(days=7),
    'ROTATE_REFRESH_TOKENS': True,
    'BLACKLIST_AFTER_ROTATION': True,
    'AUTH_HEADER_TYPES': ('Bearer',),
}


# OpenAPI / Swagger Docs
SPECTACULAR_SETTINGS = {
    'TITLE': 'Purse TIME API',
    'DESCRIPTION': 'Django REST Framework & Strawberry GraphQL CMS/Showroom API for Purse TIME.',
    'VERSION': '1.0.0',
    'SERVE_INCLUDE_SCHEMA': False,
}


# Email
EMAIL_BACKEND = os.getenv(
    'DJANGO_EMAIL_BACKEND',
    'django.core.mail.backends.console.EmailBackend',
)
DEFAULT_FROM_EMAIL = os.getenv('DEFAULT_FROM_EMAIL', 'noreply@pursetime.example.com')
