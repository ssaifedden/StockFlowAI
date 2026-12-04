from datetime import datetime, timezone
from .models import EventFact

def handle_event(event_type, payload, envelope):
    company_id = payload.get("company_id")
    if company_id is None:
        return
    raw_time = envelope.get("occurred_at")
    occurred_at = datetime.fromisoformat(raw_time.replace("Z", "+00:00")) if raw_time else datetime.now(timezone.utc)
    EventFact.objects.create(event_id=envelope["event_id"], event_type=event_type, company_id=int(company_id), occurred_at=occurred_at, payload=payload)
