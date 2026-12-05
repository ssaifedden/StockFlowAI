from datetime import datetime, timezone

from .models import EventFact


def handle_event(event_type, payload, envelope):
    # Operational events are intentionally outside the reporting projection.
    if event_type.startswith("system."):
        return

    company_id = payload.get("company_id")
    if company_id is None:
        # Do not acknowledge a reportable event that cannot be safely tenant-scoped.
        # Raising lets the consumer roll back its Inbox receipt and retry/alert.
        raise ValueError(
            f"Reportable event {event_type!r} is missing payload.company_id"
        )

    raw_time = envelope.get("occurred_at")
    occurred_at = (
        datetime.fromisoformat(raw_time.replace("Z", "+00:00"))
        if raw_time
        else datetime.now(timezone.utc)
    )
    if occurred_at.tzinfo is None or occurred_at.utcoffset() is None:
        raise ValueError("Reportable events must include a timezone-aware occurred_at")

    EventFact.objects.create(
        event_id=envelope["event_id"],
        event_type=event_type,
        company_id=int(company_id),
        occurred_at=occurred_at,
        payload=payload,
    )
