from django.urls import path
from drf_spectacular.views import SpectacularAPIView
from rest_framework.permissions import AllowAny

from .health import ReadinessView


def service_urls(prefix):
    """Platform endpoints every service exposes under its gateway prefix."""
    return [
        path(f"api/{prefix}/health/", ReadinessView.as_view(), name="readiness"),
        path(
            f"api/{prefix}/schema/",
            SpectacularAPIView.as_view(authentication_classes=[], permission_classes=[AllowAny]),
            name="openapi-schema",
        ),
    ]
