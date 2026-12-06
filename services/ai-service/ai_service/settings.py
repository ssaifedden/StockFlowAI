import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
SECRET_KEY = os.getenv("DJANGO_SECRET_KEY")
if not SECRET_KEY:
    raise RuntimeError("DJANGO_SECRET_KEY must be configured")
DEBUG = os.getenv("DJANGO_DEBUG", "false").lower() == "true"
ALLOWED_HOSTS = [
    x.strip() for x in os.getenv("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1,ai-service").split(",") if x.strip()
]

INSTALLED_APPS = [
    "django.contrib.contenttypes",
    "django.contrib.auth",
    "rest_framework",
    "eventing",
    "ai",
]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.middleware.common.CommonMiddleware",
]
ROOT_URLCONF = "ai_service.urls"
WSGI_APPLICATION = "ai_service.wsgi.application"

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": os.getenv("AI_DB_NAME", "stockflow_ai"),
        "USER": os.getenv("AI_DB_USER", "stockflow_ai"),
        "PASSWORD": os.getenv("AI_DB_PASSWORD", ""),
        "HOST": os.getenv("AI_DB_HOST", "localhost"),
        "PORT": os.getenv("AI_DB_PORT", "5432"),
        "CONN_MAX_AGE": 60,
    }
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

# Peer services read with the caller's own token, so their permission checks still apply.
CATALOG_SERVICE_URL = os.getenv("CATALOG_SERVICE_URL", "http://catalog-service:8000").rstrip("/")
INVENTORY_SERVICE_URL = os.getenv("INVENTORY_SERVICE_URL", "http://inventory-service:8000").rstrip("/")
CRM_SERVICE_URL = os.getenv("CRM_SERVICE_URL", "http://crm-service:8000").rstrip("/")
REPORTING_SERVICE_URL = os.getenv("REPORTING_SERVICE_URL", "http://reporting-service:8000").rstrip("/")

# Planning parameters (see ai/replenishment.py).
AI_HISTORY_DAYS = int(os.getenv("AI_HISTORY_DAYS", "90"))
AI_REVIEW_DAYS = int(os.getenv("AI_REVIEW_DAYS", "14"))
AI_DEFAULT_LEAD_TIME_DAYS = int(os.getenv("AI_DEFAULT_LEAD_TIME_DAYS", "7"))

RABBITMQ_URL = os.getenv("RABBITMQ_URL", "amqp://guest:guest@rabbitmq:5672/%2F")
EVENT_EXCHANGE = os.getenv("EVENT_EXCHANGE", "stockflow.events")
EVENT_QUEUE = os.getenv("EVENT_QUEUE", "stockflow.ai")
EVENT_CONSUMER_NAME = os.getenv("EVENT_CONSUMER_NAME", "ai-replenishment-v1")
EVENT_ROUTING_KEYS = [
    x.strip()
    for x in os.getenv(
        "EVENT_ROUTING_KEYS",
        "inventory.stock_out.completed,inventory.stock_in.completed,"
        "purchases.order.approved,purchases.order.cancelled,purchases.goods_receipt.completed",
    ).split(",")
    if x.strip()
]
EVENT_HANDLER = "ai.handlers.handle_event"
EVENT_MAX_RETRY_ATTEMPTS = max(0, int(os.getenv("EVENT_MAX_RETRY_ATTEMPTS", "5")))
EVENT_RETRY_DELAY_MS = max(1000, int(os.getenv("EVENT_RETRY_DELAY_MS", "30000")))

SERVICE_NAME = "ai-service"
INSTALLED_APPS += ["drf_spectacular", "stockflow_common"]
MIDDLEWARE.insert(0, "stockflow_common.metrics.PrometheusMetricsMiddleware")  # Prometheus: GET /metrics
REST_FRAMEWORK["DEFAULT_SCHEMA_CLASS"] = "drf_spectacular.openapi.AutoSchema"
SPECTACULAR_SETTINGS = {
    "TITLE": "StockFlowAI AI API",
    "DESCRIPTION": "Demand forecasts and replenishment proposals. Served through the API gateway under /api/ai/.",
    "VERSION": "1.0.0",
    "SERVE_INCLUDE_SCHEMA": False,
    "SCHEMA_PATH_PREFIX": r"/api/ai/",
    "PREPROCESSING_HOOKS": ["stockflow_common.openapi.hide_internal_endpoints"],
    "COMPONENT_SPLIT_REQUEST": True,
}
