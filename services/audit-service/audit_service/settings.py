import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
SECRET_KEY = os.getenv("DJANGO_SECRET_KEY")
if not SECRET_KEY:
    raise RuntimeError("DJANGO_SECRET_KEY must be configured")
DEBUG = os.getenv("DJANGO_DEBUG", "false").lower() == "true"
ALLOWED_HOSTS = [
    x.strip()
    for x in os.getenv("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1,audit-service").split(",")
    if x.strip()
]

INSTALLED_APPS = [
    "django.contrib.contenttypes",
    "django.contrib.auth",
    "rest_framework",
    "eventing",
    "audit",
]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.middleware.common.CommonMiddleware",
]
ROOT_URLCONF = "audit_service.urls"
WSGI_APPLICATION = "audit_service.wsgi.application"

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": os.getenv("AUDIT_DB_NAME", "stockflow_audit"),
        "USER": os.getenv("AUDIT_DB_USER", "stockflow_audit"),
        "PASSWORD": os.getenv("AUDIT_DB_PASSWORD", ""),
        "HOST": os.getenv("AUDIT_DB_HOST", "localhost"),
        "PORT": os.getenv("AUDIT_DB_PORT", "5432"),
        "CONN_MAX_AGE": 60,
    }
}
# Read-only connection to the legacy monolith database, used only by the
# explicit ``import_legacy_audit`` command.
if os.getenv("LEGACY_AUDIT_DB_NAME"):
    DATABASES["legacy_audit"] = {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": os.getenv("LEGACY_AUDIT_DB_NAME"),
        "USER": os.getenv("LEGACY_AUDIT_DB_USER", ""),
        "PASSWORD": os.getenv("LEGACY_AUDIT_DB_PASSWORD", ""),
        "HOST": os.getenv("LEGACY_AUDIT_DB_HOST", "host.docker.internal"),
        "PORT": os.getenv("LEGACY_AUDIT_DB_PORT", "5432"),
        "CONN_MAX_AGE": 0,
        "OPTIONS": {"options": "-c default_transaction_read_only=on"},
    }

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
USE_TZ = True
TIME_ZONE = "UTC"

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ["stockflow_common.authentication.AuthServiceAuthentication"],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
}
AUTH_SERVICE_URL = os.getenv("AUTH_SERVICE_URL", "http://auth-service:8000").rstrip("/")
AUTH_SERVICE_SHARED_SECRET = os.getenv("AUTH_SERVICE_SHARED_SECRET", "")
# Seconds an Auth introspection answer is reused (stockflow_common.authentication); 0 disables.
AUTH_INTROSPECTION_CACHE_SECONDS = int(os.getenv("AUTH_INTROSPECTION_CACHE_SECONDS", "30"))

RABBITMQ_URL = os.getenv("RABBITMQ_URL", "amqp://guest:guest@rabbitmq:5672/%2F")
EVENT_EXCHANGE = os.getenv("EVENT_EXCHANGE", "stockflow.events")
EVENT_QUEUE = os.getenv("EVENT_QUEUE", "stockflow.audit")
EVENT_CONSUMER_NAME = os.getenv("EVENT_CONSUMER_NAME", "audit-trail-v1")
EVENT_ROUTING_KEYS = [x.strip() for x in os.getenv("EVENT_ROUTING_KEYS", "audit.#").split(",") if x.strip()]
EVENT_HANDLER = "audit.handlers.handle_event"
EVENT_MAX_RETRY_ATTEMPTS = max(0, int(os.getenv("EVENT_MAX_RETRY_ATTEMPTS", "5")))
EVENT_RETRY_DELAY_MS = max(1000, int(os.getenv("EVENT_RETRY_DELAY_MS", "30000")))

# Shared platform endpoints (services/common): readiness probe and OpenAPI schema
# at /api/audit/health/ and /api/audit/schema/.
SERVICE_NAME = "audit-service"
INSTALLED_APPS += ["drf_spectacular", "stockflow_common"]
MIDDLEWARE.insert(0, "stockflow_common.metrics.PrometheusMetricsMiddleware")  # Prometheus: GET /metrics
REST_FRAMEWORK["DEFAULT_SCHEMA_CLASS"] = "drf_spectacular.openapi.AutoSchema"
SPECTACULAR_SETTINGS = {
    "TITLE": "StockFlowAI Audit API",
    "DESCRIPTION": "Served through the API gateway under /api/audit/. Authenticate with POST /api/auth/login/.",
    "VERSION": "1.0.0",
    "SERVE_INCLUDE_SCHEMA": False,
    "SCHEMA_PATH_PREFIX": r"/api/audit/",
    "PREPROCESSING_HOOKS": ["stockflow_common.openapi.hide_internal_endpoints"],
    "COMPONENT_SPLIT_REQUEST": True,
}
