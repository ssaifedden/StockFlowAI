import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")
SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "")
if not SECRET_KEY:
    raise RuntimeError("DJANGO_SECRET_KEY must be configured; refusing to start with an unsafe default.")
DEBUG = os.environ.get("DJANGO_DEBUG", "false").lower() == "true"
ALLOWED_HOSTS = [x.strip() for x in os.environ.get("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1").split(",") if x.strip()]

INSTALLED_APPS = [
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "rest_framework",
    "rest_framework.authtoken",
    "accounts",
]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
]
ROOT_URLCONF = "auth_service.urls"
TEMPLATES = []
WSGI_APPLICATION = "auth_service.wsgi.application"
ASGI_APPLICATION = "auth_service.asgi.application"

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": os.environ.get("AUTH_DB_NAME", "stockflow_auth"),
        "USER": os.environ.get("AUTH_DB_USER", "stockflow_auth"),
        "PASSWORD": os.environ.get("AUTH_DB_PASSWORD", ""),
        "HOST": os.environ.get("AUTH_DB_HOST", "localhost"),
        "PORT": os.environ.get("AUTH_DB_PORT", "5432"),
        "CONN_MAX_AGE": int(os.environ.get("DB_CONN_MAX_AGE", "60")),
    }
}

AUTH_USER_MODEL = "accounts.User"
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]
LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ["rest_framework.authentication.TokenAuthentication"],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_THROTTLE_CLASSES": [
        "rest_framework.throttling.AnonRateThrottle",
        "rest_framework.throttling.UserRateThrottle",
    ],
    "DEFAULT_THROTTLE_RATES": {"anon": "30/hour", "user": "1000/hour", "login": "5/minute"},
}
SERVICE_SHARED_SECRET = os.environ.get("AUTH_SERVICE_SHARED_SECRET", "")

# Optional read-only source connection used only by the one-time legacy data import.
if os.environ.get("LEGACY_AUTH_DB_NAME"):
    DATABASES["legacy_auth"] = {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": os.environ["LEGACY_AUTH_DB_NAME"],
        "USER": os.environ.get("LEGACY_AUTH_DB_USER", ""),
        "PASSWORD": os.environ.get("LEGACY_AUTH_DB_PASSWORD", ""),
        "HOST": os.environ.get("LEGACY_AUTH_DB_HOST", "localhost"),
        "PORT": os.environ.get("LEGACY_AUTH_DB_PORT", "5432"),
        "CONN_MAX_AGE": 0,
        "OPTIONS": {"options": "-c default_transaction_read_only=on"},
    }

# Audit trail: authenticated API mutations are written to the local outbox
# and published to the Audit Service (see services/eventing/audit.py).
AUDIT_SERVICE_NAME = "auth"
if "eventing" not in INSTALLED_APPS:
    INSTALLED_APPS.append("eventing")
MIDDLEWARE.append("eventing.audit.AuditOutboxMiddleware")
RABBITMQ_URL = os.getenv("RABBITMQ_URL", "amqp://guest:guest@rabbitmq:5672/%2F")
EVENT_EXCHANGE = os.getenv("EVENT_EXCHANGE", "stockflow.events")

# Shared platform endpoints (services/common): readiness probe and OpenAPI schema
# at /api/auth/health/ and /api/auth/schema/.
SERVICE_NAME = "auth-service"
INSTALLED_APPS += ["drf_spectacular", "stockflow_common"]
REST_FRAMEWORK["DEFAULT_SCHEMA_CLASS"] = "drf_spectacular.openapi.AutoSchema"
SPECTACULAR_SETTINGS = {
    "TITLE": "StockFlowAI Auth API",
    "DESCRIPTION": "Served through the API gateway under /api/auth/. Authenticate with POST /api/auth/login/.",
    "VERSION": "1.0.0",
    "SERVE_INCLUDE_SCHEMA": False,
    "SCHEMA_PATH_PREFIX": r"/api/auth/",
    "PREPROCESSING_HOOKS": ["stockflow_common.openapi.hide_internal_endpoints"],
    "COMPONENT_SPLIT_REQUEST": True,
}
