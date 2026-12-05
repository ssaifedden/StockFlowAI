import logging

from django.conf import settings
from django.db import connections
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

logger = logging.getLogger(__name__)


class ReadinessView(APIView):
    """Readiness probe: the service is up **and** its own database answers.

    Liveness stays on ``/health/`` (no database access) for Docker restarts;
    this endpoint is public through the gateway at ``/api/<prefix>/health/``.
    """

    authentication_classes = []
    permission_classes = [AllowAny]
    schema = None  # not part of the public business API

    def get(self, request):
        checks = {}
        healthy = True
        try:
            with connections["default"].cursor() as cursor:
                cursor.execute("SELECT 1")
            checks["database"] = "ok"
        except Exception:
            logger.exception("Readiness database check failed")
            checks["database"] = "unavailable"
            healthy = False
        return Response(
            {
                "service": getattr(settings, "SERVICE_NAME", "unknown-service"),
                "status": "ok" if healthy else "unavailable",
                "checks": checks,
            },
            status=200 if healthy else 503,
        )
