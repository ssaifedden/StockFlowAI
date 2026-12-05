"""Copy the legacy monolith ``audit_events`` table into the Audit Service.

Explicit and idempotent: each legacy row gets a deterministic UUID derived from
its legacy id, so re-running skips rows already imported. The legacy database
is opened read-only (configure ``LEGACY_AUDIT_DB_*``).
"""
import uuid

from django.core.management.base import BaseCommand, CommandError
from django.db import connections, transaction

from audit.models import AuditEvent

LEGACY_NAMESPACE = uuid.UUID("6f1c3c2e-2b0a-4f43-9a6c-1e1f5b0a7d21")
COLUMNS = (
    "id", "company_id", "actor_id", "action", "resource", "method", "path",
    "status_code", "request_id", "ip_address", "user_agent", "metadata", "created_at",
)


def legacy_event_id(legacy_id):
    return uuid.uuid5(LEGACY_NAMESPACE, f"monolith-audit-{legacy_id}")


class Command(BaseCommand):
    help = "Import legacy monolith audit events (read-only source, idempotent)."

    def add_arguments(self, parser):
        parser.add_argument("--batch-size", type=int, default=1000)
        parser.add_argument("--dry-run", action="store_true")

    def handle(self, *args, batch_size, dry_run, **options):
        if "legacy_audit" not in connections.databases:
            raise CommandError("Set LEGACY_AUDIT_DB_NAME (and credentials) to import legacy audit events.")
        last_id, imported, skipped = 0, 0, 0
        with connections["legacy_audit"].cursor() as cursor:
            while True:
                cursor.execute(
                    f"SELECT {', '.join(COLUMNS)} FROM audit_events WHERE id > %s ORDER BY id LIMIT %s",
                    [last_id, batch_size],
                )
                rows = [dict(zip(COLUMNS, row)) for row in cursor.fetchall()]
                if not rows:
                    break
                last_id = rows[-1]["id"]
                ids = {legacy_event_id(row["id"]): row for row in rows}
                existing = set(AuditEvent.objects.filter(event_id__in=ids).values_list("event_id", flat=True))
                new = [
                    AuditEvent(
                        event_id=event_id,
                        source_service="legacy-monolith",
                        company_id=row["company_id"],
                        actor_id=row["actor_id"],
                        action=row["action"],
                        resource=row["resource"] or "",
                        method=row["method"],
                        path=row["path"],
                        status_code=row["status_code"],
                        request_id=row["request_id"] or "",
                        ip_address=row["ip_address"],
                        user_agent=row["user_agent"] or "",
                        metadata={**(row["metadata"] or {}), "legacy_id": row["id"]}
                        if isinstance(row["metadata"], dict) else {"legacy_id": row["id"]},
                        occurred_at=row["created_at"],
                    )
                    for event_id, row in ids.items()
                    if event_id not in existing
                ]
                skipped += len(rows) - len(new)
                if new and not dry_run:
                    with transaction.atomic():
                        AuditEvent.objects.bulk_create(new, ignore_conflicts=True)
                imported += len(new)
        verb = "Would import" if dry_run else "Imported"
        self.stdout.write(self.style.SUCCESS(f"{verb} {imported} legacy audit events; {skipped} already present."))
