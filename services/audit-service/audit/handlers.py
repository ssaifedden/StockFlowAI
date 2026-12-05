"""RabbitMQ handler that turns ``audit.*`` events into append-only rows."""
import ipaddress
import logging
from datetime import timezone as dt_timezone

from django.utils.dateparse import parse_datetime
from django.utils import timezone

from .models import AuditEvent

logger = logging.getLogger(__name__)


def _clean_ip(value):
    if not value:
        return None
    try:
        return str(ipaddress.ip_address(str(value).strip()))
    except ValueError:
        return None


def _occurred_at(payload, envelope):
    for raw in (payload.get("occurred_at"), envelope.get("occurred_at")):
        if raw:
            parsed = parse_datetime(str(raw))
            if parsed is not None:
                return parsed if timezone.is_aware(parsed) else timezone.make_aware(parsed, dt_timezone.utc)
    return timezone.now()


def handle_event(event_type, payload, envelope):
    if not event_type.startswith("audit."):
        # Bound only to audit.#; anything else is a routing mistake. Ignore
        # rather than fail forever in the retry loop.
        logger.warning("Audit consumer ignored non-audit event %s", event_type)
        return
    try:
        company_id = int(payload["company_id"])
        method = str(payload["method"]).upper()[:10]
        status_code = int(payload["status_code"])
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError(f"Audit event {envelope.get('event_id')} is missing required fields.") from exc
    if company_id <= 0 or not 100 <= status_code <= 599:
        raise ValueError(f"Audit event {envelope.get('event_id')} has invalid values.")

    actor_id = payload.get("actor_id")
    service = str(payload.get("service") or event_type.split(".")[1])[:60]
    AuditEvent.objects.get_or_create(
        event_id=envelope["event_id"],
        defaults={
            "source_service": service,
            "company_id": company_id,
            "actor_id": int(actor_id) if actor_id not in (None, "") else None,
            "actor_email": str(payload.get("actor_email") or "")[:254],
            "action": str(payload.get("action") or f"API.{method}")[:120],
            "resource": str(payload.get("resource") or "")[:160],
            "method": method,
            "path": str(payload.get("path") or "")[:500],
            "status_code": status_code,
            "request_id": str(payload.get("request_id") or "")[:100],
            "ip_address": _clean_ip(payload.get("ip_address")),
            "user_agent": str(payload.get("user_agent") or "")[:500],
            "metadata": {"status_code": status_code},
            "occurred_at": _occurred_at(payload, envelope),
        },
    )
