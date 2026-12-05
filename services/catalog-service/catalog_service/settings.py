import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY")
if not SECRET_KEY:
    raise RuntimeError("DJANGO_SECRET_KEY must be configured")
DEBUG = os.getenv("DJANGO_DEBUG", "false").lower() == "true"
ALLOWED_HOSTS = [x.strip() for x in os.getenv("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1,catalog-service").split(",") if x.strip()]
INSTALLED_APPS = ["django.contrib.contenttypes", "django.contrib.auth", "rest_framework", "catalog"]
MIDDLEWARE = ["django.middleware.security.SecurityMiddleware", "django.middleware.common.CommonMiddleware"]
ROOT_URLCONF = "catalog_service.urls"
WSGI_APPLICATION = "catalog_service.wsgi.application"

DATABASES = {"default": {
    "ENGINE": "django.db.backends.postgresql",
    "NAME": os.getenv("CATALOG_DB_NAME", "stockflow_catalog"),
    "USER": os.getenv("CATALOG_DB_USER", "stockflow_catalog"),
    "PASSWORD": os.getenv("CATALOG_DB_PASSWORD", ""),
    "HOST": os.getenv("CATALOG_DB_HOST", "localhost"),
    "PORT": os.getenv("CATALOG_DB_PORT", "5432"),
    "CONN_MAX_AGE": 60,
}}
# Optional, read-only legacy source for the explicit one-time import command.
if os.getenv("LEGACY_CATALOG_DB_NAME"):
    DATABASES["legacy_catalog"] = {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": os.getenv("LEGACY_CATALOG_DB_NAME"),
        "USER": os.getenv("LEGACY_CATALOG_DB_USER", ""),
        "PASSWORD": os.getenv("LEGACY_CATALOG_DB_PASSWORD", ""),
        "HOST": os.getenv("LEGACY_CATALOG_DB_HOST", "host.docker.internal"),
        "PORT": os.getenv("LEGACY_CATALOG_DB_PORT", "5432"),
        "CONN_MAX_AGE": 0,
        "OPTIONS": {"options": "-c default_transaction_read_only=on"},
    }
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
USE_TZ = True
TIME_ZONE = "UTC"
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ["catalog.authentication.AuthServiceAuthentication"],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
}
AUTH_SERVICE_URL = os.getenv("AUTH_SERVICE_URL", "http://auth-service:8000").rstrip("/")
AUTH_SERVICE_SHARED_SECRET = os.getenv("AUTH_SERVICE_SHARED_SECRET", "")

# Audit trail: authenticated API mutations are written to the local outbox
# and published to the Audit Service (see services/eventing/audit.py).
AUDIT_SERVICE_NAME = "catalog"
if "eventing" not in INSTALLED_APPS:
    INSTALLED_APPS.append("eventing")
MIDDLEWARE.append("eventing.audit.AuditOutboxMiddleware")
RABBITMQ_URL = os.getenv("RABBITMQ_URL", "amqp://guest:guest@rabbitmq:5672/%2F")
EVENT_EXCHANGE = os.getenv("EVENT_EXCHANGE", "stockflow.events")
