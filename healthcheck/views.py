import logging

from django.db import connections
from django.http import JsonResponse
from django.views.decorators.http import require_GET


logger = logging.getLogger(__name__)

DATABASE_ALIASES = ("default", "catalog", "inventory", "crm", "sales", "purchases")


@require_GET
def liveness(request):
    """Confirm that the Django process is responding."""
    return JsonResponse({"status": "ok"})


@require_GET
def readiness(request):
    """Check every configured service database without exposing credentials/errors."""
    checks = {}
    for alias in DATABASE_ALIASES:
        try:
            connection = connections[alias]
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1")
                cursor.fetchone()
            checks[alias] = "ok"
        except Exception:
            logger.exception("Readiness database check failed for alias %s", alias)
            checks[alias] = "unavailable"

    ready = all(value == "ok" for value in checks.values())
    return JsonResponse(
        {"status": "ok" if ready else "degraded", "databases": checks},
        status=200 if ready else 503,
    )
