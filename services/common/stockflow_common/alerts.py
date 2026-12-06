"""Shared pieces for the per-service alert endpoints (contract: docs/ALERTS_API.md).

Each service computes its own alerts from its own data; this module only gives them one
shape, one order, the saga checks used by every service that runs sagas, and the
service-token check for the internal route used by the e-mail digest.
"""
import hmac
from datetime import timedelta

from django.apps import apps
from django.conf import settings
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response

SEVERITY_ORDER = {"HIGH": 0, "MEDIUM": 1, "LOW": 2}
STUCK_RETRY_ATTEMPTS = 3
STUCK_AFTER = timedelta(minutes=15)
ERROR_PREVIEW = 200


def alert(alert_id, alert_type, severity, since, link, data):
    if severity not in SEVERITY_ORDER:
        raise ValueError(f"Unknown severity {severity!r}")
    return {
        "id": alert_id,
        "type": alert_type,
        "severity": severity,
        "since": since.isoformat() if hasattr(since, "isoformat") else since,
        "link": link,
        "data": data,
    }


def sort_alerts(alerts):
    """HIGH first, then MEDIUM, then LOW; oldest first inside a severity (no date last)."""
    return sorted(alerts, key=lambda item: (SEVERITY_ORDER[item["severity"]], item["since"] is None, item["since"] or ""))


def alerts_response(service, alerts):
    alerts = sort_alerts(alerts)
    return Response({
        "service": service,
        "generated_at": timezone.now().isoformat(),
        "count": len(alerts),
        "alerts": alerts,
    })


def saga_alerts(company_id, link, now=None):
    """FAILED sagas (HIGH) and sagas that stopped making progress (MEDIUM)."""
    if not apps.is_installed("eventing"):
        return []
    from eventing.models import SagaExecution

    now = now or timezone.now()
    status = SagaExecution.Status
    candidates = SagaExecution.objects.filter(
        company_id=company_id,
        status__in=[status.FAILED, status.RETRY, status.PENDING, status.RUNNING],
    ).order_by("created_at")[:200]
    found = []
    for saga in candidates:
        if saga.status == status.FAILED:
            alert_type, severity = "FAILED_SAGA", "HIGH"
        elif saga.status == status.RETRY and saga.attempts >= STUCK_RETRY_ATTEMPTS:
            alert_type, severity = "STUCK_SAGA", "MEDIUM"
        elif saga.status in (status.PENDING, status.RUNNING) and saga.updated_at <= now - STUCK_AFTER:
            alert_type, severity = "STUCK_SAGA", "MEDIUM"
        else:
            continue
        data = {
            "saga_id": str(saga.saga_id),
            "saga_type": saga.saga_type,
            "aggregate_type": saga.aggregate_type,
            "aggregate_id": saga.aggregate_id,
            "attempts": saga.attempts,
            "last_error": (saga.last_error or "")[:ERROR_PREVIEW],
        }
        if alert_type == "STUCK_SAGA":
            data["status"] = saga.status
        found.append(alert(f"saga-{saga.saga_id}", alert_type, severity, saga.updated_at, link, data))
    return found


def require_service_token(request):
    """Internal routes: the caller must present the shared service secret."""
    expected = getattr(settings, "SERVICE_SHARED_SECRET", "") or getattr(settings, "AUTH_SERVICE_SHARED_SECRET", "")
    supplied = request.headers.get("X-Service-Token", "")
    if not expected or not supplied or not hmac.compare_digest(supplied, expected):
        raise PermissionDenied("Invalid service credentials.")


def company_id_param(request):
    try:
        company_id = int(request.query_params.get("company_id", ""))
    except ValueError:
        company_id = 0
    if company_id <= 0:
        raise ValidationError({"company_id": "A positive company id is required."})
    return company_id


# --- OpenAPI description (schema only) -------------------------------------------------
from rest_framework import serializers  # noqa: E402


class AlertSerializer(serializers.Serializer):
    id = serializers.CharField(help_text="Stable while the alert exists; used to remember dismissals.")
    type = serializers.CharField(help_text="OUT_OF_STOCK, LOW_STOCK, OVERDUE_INVOICE, FAILED_SAGA, STUCK_SAGA or SUPPLIER_INVOICE_TO_REVIEW.")
    severity = serializers.CharField(help_text="HIGH, MEDIUM or LOW.")
    since = serializers.CharField(allow_null=True, help_text="ISO date or date-time the problem started, if known.")
    link = serializers.CharField(help_text="Frontend route where the problem is handled.")
    data = serializers.DictField(help_text="Type-specific fields; see docs/ALERTS_API.md.")


class AlertsResponseSerializer(serializers.Serializer):
    service = serializers.CharField()
    generated_at = serializers.DateTimeField()
    count = serializers.IntegerField()
    alerts = AlertSerializer(many=True)
