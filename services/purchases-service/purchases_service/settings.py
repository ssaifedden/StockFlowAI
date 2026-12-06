import os
from pathlib import Path
BASE_DIR=Path(__file__).resolve().parent.parent
SECRET_KEY=os.getenv("DJANGO_SECRET_KEY")
if not SECRET_KEY: raise RuntimeError("DJANGO_SECRET_KEY must be configured")
DEBUG=os.getenv("DJANGO_DEBUG","false").lower()=="true"
ALLOWED_HOSTS=[x.strip() for x in os.getenv("DJANGO_ALLOWED_HOSTS","localhost,127.0.0.1,purchases-service").split(",") if x.strip()]
INSTALLED_APPS=["django.contrib.contenttypes","django.contrib.auth","rest_framework","purchases","eventing"]
MIDDLEWARE=["django.middleware.security.SecurityMiddleware","django.middleware.common.CommonMiddleware"]
ROOT_URLCONF="purchases_service.urls"
WSGI_APPLICATION="purchases_service.wsgi.application"
DATABASES={"default":{"ENGINE":"django.db.backends.postgresql","NAME":os.getenv("PURCHASES_DB_NAME","stockflow_purchases"),"USER":os.getenv("PURCHASES_DB_USER","stockflow_purchases"),"PASSWORD":os.getenv("PURCHASES_DB_PASSWORD",""),"HOST":os.getenv("PURCHASES_DB_HOST","localhost"),"PORT":os.getenv("PURCHASES_DB_PORT","5432"),"CONN_MAX_AGE":60}}
if os.getenv("LEGACY_PURCHASES_DB_NAME"):
 DATABASES["legacy_purchases"]={"ENGINE":"django.db.backends.postgresql","NAME":os.getenv("LEGACY_PURCHASES_DB_NAME"),"USER":os.getenv("LEGACY_PURCHASES_DB_USER",""),"PASSWORD":os.getenv("LEGACY_PURCHASES_DB_PASSWORD",""),"HOST":os.getenv("LEGACY_PURCHASES_DB_HOST","host.docker.internal"),"PORT":os.getenv("LEGACY_PURCHASES_DB_PORT","5432"),"CONN_MAX_AGE":0,"OPTIONS":{"options":"-c default_transaction_read_only=on"}}
DEFAULT_AUTO_FIELD="django.db.models.BigAutoField"
USE_TZ=True
TIME_ZONE="UTC"
REST_FRAMEWORK={"DEFAULT_AUTHENTICATION_CLASSES":["stockflow_common.authentication.AuthServiceAuthentication"],"DEFAULT_PERMISSION_CLASSES":["rest_framework.permissions.IsAuthenticated"],"DEFAULT_RENDERER_CLASSES":["rest_framework.renderers.JSONRenderer"]}
AUTH_SERVICE_URL=os.getenv("AUTH_SERVICE_URL","http://auth-service:8000").rstrip("/")
AUTH_SERVICE_SHARED_SECRET=os.getenv("AUTH_SERVICE_SHARED_SECRET","")
# Seconds an Auth introspection answer is reused (stockflow_common.authentication); 0 disables.
AUTH_INTROSPECTION_CACHE_SECONDS = int(os.getenv("AUTH_INTROSPECTION_CACHE_SECONDS", "30"))
CATALOG_SERVICE_URL=os.getenv("CATALOG_SERVICE_URL","http://catalog-service:8000").rstrip("/")
CRM_SERVICE_URL=os.getenv("CRM_SERVICE_URL","http://crm-service:8000").rstrip("/")
INVENTORY_SERVICE_URL=os.getenv("INVENTORY_SERVICE_URL","http://inventory-service:8000").rstrip("/")
SERVICE_SHARED_SECRET=os.getenv("SERVICE_SHARED_SECRET",AUTH_SERVICE_SHARED_SECRET)

SUPPLIER_SERVICE_URL=os.getenv("CRM_SERVICE_URL","http://crm-service:8000").rstrip("/")
INVENTORY_SERVICE_URL=os.getenv("INVENTORY_SERVICE_URL","http://inventory-service:8000").rstrip("/")
SERVICE_SHARED_SECRET=os.getenv("SERVICE_SHARED_SECRET",AUTH_SERVICE_SHARED_SECRET)

RABBITMQ_URL=os.getenv("RABBITMQ_URL","amqp://guest:guest@rabbitmq:5672/%2F")
EVENT_EXCHANGE=os.getenv("EVENT_EXCHANGE","stockflow.events")

DOCUMENT_SERVICE_URL=os.getenv("DOCUMENT_SERVICE_URL","http://documents-service:8000").rstrip("/")

# Audit trail: authenticated API mutations are written to the local outbox
# and published to the Audit Service (see services/eventing/audit.py).
AUDIT_SERVICE_NAME = "purchases"
if "eventing" not in INSTALLED_APPS:
    INSTALLED_APPS.append("eventing")
MIDDLEWARE.append("eventing.audit.AuditOutboxMiddleware")

# Shared platform endpoints (services/common): readiness probe and OpenAPI schema
# at /api/purchases/health/ and /api/purchases/schema/.
SERVICE_NAME = "purchases-service"
INSTALLED_APPS += ["drf_spectacular", "stockflow_common"]
MIDDLEWARE.insert(0, "stockflow_common.metrics.PrometheusMetricsMiddleware")  # Prometheus: GET /metrics
REST_FRAMEWORK["DEFAULT_SCHEMA_CLASS"] = "drf_spectacular.openapi.AutoSchema"
SPECTACULAR_SETTINGS = {
    "TITLE": "StockFlowAI Purchases API",
    "DESCRIPTION": "Served through the API gateway under /api/purchases/. Authenticate with POST /api/auth/login/.",
    "VERSION": "1.0.0",
    "SERVE_INCLUDE_SCHEMA": False,
    "SCHEMA_PATH_PREFIX": r"/api/purchases/",
    "PREPROCESSING_HOOKS": ["stockflow_common.openapi.hide_internal_endpoints"],
    "COMPONENT_SPLIT_REQUEST": True,
}
