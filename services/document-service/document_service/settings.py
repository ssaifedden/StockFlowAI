import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "")
if not SECRET_KEY:
    raise RuntimeError("DJANGO_SECRET_KEY must be configured")
DEBUG = os.getenv("DJANGO_DEBUG", "false").lower() == "true"
ALLOWED_HOSTS = [
    value.strip()
    for value in os.getenv("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1,documents-service").split(",")
    if value.strip()
]

INSTALLED_APPS = [
    "django.contrib.contenttypes",
    "django.contrib.auth",
    "rest_framework",
    "documents",
]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.middleware.common.CommonMiddleware",
]
ROOT_URLCONF = "document_service.urls"
WSGI_APPLICATION = "document_service.wsgi.application"

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": os.getenv("DOCUMENTS_DB_NAME", "stockflow_documents"),
        "USER": os.getenv("DOCUMENTS_DB_USER", "stockflow_documents"),
        "PASSWORD": os.getenv("DOCUMENTS_DB_PASSWORD", ""),
        "HOST": os.getenv("DOCUMENTS_DB_HOST", "localhost"),
        "PORT": os.getenv("DOCUMENTS_DB_PORT", "5432"),
        "CONN_MAX_AGE": 60,
    }
}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
USE_TZ = True
TIME_ZONE = "UTC"
MEDIA_ROOT = os.getenv("DOCUMENT_STORAGE_ROOT", "/var/lib/stockflow/documents")
MEDIA_URL = ""  # Deliberately no public media URL.
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ["stockflow_common.authentication.AuthServiceAuthentication"],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
}
AUTH_SERVICE_URL = os.getenv("AUTH_SERVICE_URL", "http://auth-service:8000").rstrip("/")
AUTH_SERVICE_SHARED_SECRET = os.getenv("AUTH_SERVICE_SHARED_SECRET", "")
# Seconds an Auth introspection answer is reused (stockflow_common.authentication); 0 disables.
AUTH_INTROSPECTION_CACHE_SECONDS = int(os.getenv("AUTH_INTROSPECTION_CACHE_SECONDS", "30"))
DOCUMENT_MAX_UPLOAD_BYTES = int(os.getenv("DOCUMENT_MAX_UPLOAD_BYTES", str(20 * 1024 * 1024)))

DOCUMENTS_RABBITMQ_HOST = os.getenv("DOCUMENTS_RABBITMQ_HOST", "rabbitmq")
DOCUMENTS_RABBITMQ_PORT = int(os.getenv("DOCUMENTS_RABBITMQ_PORT", "5672"))
DOCUMENTS_RABBITMQ_USER = os.getenv("DOCUMENTS_RABBITMQ_USER", "stockflow")
DOCUMENTS_RABBITMQ_PASSWORD = os.getenv("DOCUMENTS_RABBITMQ_PASSWORD", "")
DOCUMENTS_RABBITMQ_VHOST = os.getenv("DOCUMENTS_RABBITMQ_VHOST", "/")

# Provider selection is explicit. Docker Compose sets tesseract; outside it (tests) mock is the default.
DOCUMENT_EXTRACTION_PROVIDER = os.getenv("DOCUMENT_EXTRACTION_PROVIDER", "mock").strip().lower()

DOCUMENT_OCR_LANGUAGES = os.getenv("DOCUMENT_OCR_LANGUAGES", "fra+eng+ara")
DOCUMENT_OCR_MAX_PAGES = int(os.getenv("DOCUMENT_OCR_MAX_PAGES", "20"))

SERVICE_SHARED_SECRET = os.getenv("SERVICE_SHARED_SECRET", AUTH_SERVICE_SHARED_SECRET)

# Audit trail: authenticated API mutations are written to the local outbox
# and published to the Audit Service (see services/eventing/audit.py).
AUDIT_SERVICE_NAME = "documents"
if "eventing" not in INSTALLED_APPS:
    INSTALLED_APPS.append("eventing")
MIDDLEWARE.append("eventing.audit.AuditOutboxMiddleware")
RABBITMQ_URL = os.getenv("RABBITMQ_URL", "amqp://guest:guest@rabbitmq:5672/%2F")
EVENT_EXCHANGE = os.getenv("EVENT_EXCHANGE", "stockflow.events")

# Shared platform endpoints (services/common): readiness probe and OpenAPI schema
# at /api/documents/health/ and /api/documents/schema/.
SERVICE_NAME = "documents-service"
INSTALLED_APPS += ["drf_spectacular", "stockflow_common"]
MIDDLEWARE.insert(0, "stockflow_common.metrics.PrometheusMetricsMiddleware")  # Prometheus: GET /metrics
REST_FRAMEWORK["DEFAULT_SCHEMA_CLASS"] = "drf_spectacular.openapi.AutoSchema"
SPECTACULAR_SETTINGS = {
    "TITLE": "StockFlowAI Documents API",
    "DESCRIPTION": "Served through the API gateway under /api/documents/. Authenticate with POST /api/auth/login/.",
    "VERSION": "1.0.0",
    "SERVE_INCLUDE_SCHEMA": False,
    "SCHEMA_PATH_PREFIX": r"/api/documents/",
    "PREPROCESSING_HOOKS": ["stockflow_common.openapi.hide_internal_endpoints"],
    "COMPONENT_SPLIT_REQUEST": True,
}
