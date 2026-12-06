from django.urls import path
from drf_spectacular.views import SpectacularAPIView
from rest_framework.permissions import AllowAny

from .health import ReadinessView
from .metrics import metrics_view


def service_urls(prefix):
    """Platform endpoints every service exposes.

    Health and schema live under the gateway prefix. ``/metrics`` stays at the
    root of the service port for Prometheus; the gateway answers 404 for it.
    """
    return [
        path("metrics", metrics_view, name="prometheus-metrics"),
        path(f"api/{prefix}/health/", ReadinessView.as_view(), name="readiness"),
        path(
            f"api/{prefix}/schema/",
            SpectacularAPIView.as_view(authentication_classes=[], permission_classes=[AllowAny]),
            name="openapi-schema",
        ),
    ]
