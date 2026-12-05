"""Service-side audit capture.

``AuditOutboxMiddleware`` records every authenticated, mutating public API
request as an ``audit.<service>.api_mutation`` event in the service's own
transactional outbox. The service's outbox worker publishes it to RabbitMQ and
the Audit Service stores it in its append-only audit database.

Request and response bodies are never captured. Auditing is best effort with
respect to the HTTP response: a failure to enqueue is logged and never turns a
completed business response into an error.
"""
import ipaddress
import logging
import uuid

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from .models import enqueue_event

logger = logging.getLogger(__name__)

MUTATING_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})
AUDIT_EVENT_SUFFIX = "api_mutation"


def audit_event_type(service_name):
    return f"audit.{service_name}.{AUDIT_EVENT_SUFFIX}"


def _client_ip(request):
    # REMOTE_ADDR is observed by the server; X-Forwarded-For is client
    # controlled unless a trusted proxy chain is configured, so only the
    # gateway-provided X-Real-IP (overwritten by nginx) is preferred.
    for candidate in (request.META.get("HTTP_X_REAL_IP"), request.META.get("REMOTE_ADDR")):
        if not candidate:
            continue
        try:
            return str(ipaddress.ip_address(candidate.strip()))
        except ValueError:
            continue
    return None


def build_audit_payload(request, response, service_name):
    """Return the audit payload for a request, or ``None`` when it is not audited."""
    path = request.path or ""
    if not path.startswith("/api/") or "/internal/" in path:
        return None
    method = (request.method or "").upper()
    if method not in MUTATING_METHODS:
        return None
    user = getattr(request, "user", None)
    if not user or not getattr(user, "is_authenticated", False):
        return None
    company_id = getattr(user, "company_id", None)
    if not company_id:
        return None

    parts = [part for part in path.strip("/").split("/") if part]
    resource = "/".join(parts[:3])[:160]
    request_id = (request.headers.get("X-Request-ID", "") or "")[:100] or str(uuid.uuid4())
    actor_id = getattr(user, "pk", None) or getattr(user, "id", None)
    return {
        "service": service_name,
        "company_id": int(company_id),
        "actor_id": int(actor_id) if actor_id is not None else None,
        "actor_email": (getattr(user, "email", "") or "")[:254],
        "action": f"API.{method} {resource}"[:120],
        "resource": resource,
        "method": method,
        "path": path[:500],
        "status_code": int(response.status_code),
        "request_id": request_id,
        "ip_address": _client_ip(request),
        "user_agent": (request.headers.get("User-Agent", "") or "")[:500],
        "occurred_at": timezone.now().isoformat(),
    }


class AuditOutboxMiddleware:
    """Write an audit event to the local outbox after each audited request."""

    def __init__(self, get_response):
        self.get_response = get_response
        self.service_name = getattr(settings, "AUDIT_SERVICE_NAME", "") or "unknown-service"

    def __call__(self, request):
        response = self.get_response(request)
        try:
            payload = build_audit_payload(request, response, self.service_name)
            if payload is not None:
                with transaction.atomic():
                    enqueue_event(
                        aggregate_type="api_request",
                        aggregate_id=payload["request_id"],
                        event_type=audit_event_type(self.service_name),
                        payload=payload,
                    )
        except Exception:
            logger.exception("Could not enqueue API audit event")
        return response
