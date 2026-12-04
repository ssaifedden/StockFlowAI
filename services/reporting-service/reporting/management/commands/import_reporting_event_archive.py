import json
from datetime import datetime
from pathlib import Path
from uuid import UUID

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from reporting.models import EventFact


SUPPORTED_PREFIXES = ("sales.", "purchases.", "inventory.")


class Command(BaseCommand):
    help = (
        "Import a JSONL archive of historical domain-event envelopes into the "
        "Reporting projection. Dry-run is the default; pass --commit to write."
    )

    def add_arguments(self, parser):
        parser.add_argument("archive", help="Path to a UTF-8 JSONL event archive")
        parser.add_argument(
            "--commit",
            action="store_true",
            help="Persist validated events (without this flag the command is read-only)",
        )
        parser.add_argument(
            "--batch-size",
            type=int,
            default=500,
            help="Number of events per transaction (1-5000; default 500)",
        )

    def handle(self, *args, **options):
        archive = Path(options["archive"])
        batch_size = options["batch_size"]
        commit = options["commit"]

        if not archive.is_file():
            raise CommandError(f"Archive file does not exist: {archive}")
        if not 1 <= batch_size <= 5000:
            raise CommandError("--batch-size must be between 1 and 5000")

        totals = {"read": 0, "eligible": 0, "ignored": 0, "duplicates": 0, "imported": 0}
        seen = {}

        try:
            with archive.open("r", encoding="utf-8") as stream:
                batch = []
                for line_number, raw_line in enumerate(stream, start=1):
                    if not raw_line.strip():
                        continue
                    totals["read"] += 1
                    try:
                        envelope = json.loads(raw_line)
                        fact = self._parse_envelope(envelope)
                    except (json.JSONDecodeError, TypeError, ValueError, KeyError) as exc:
                        raise CommandError(f"Invalid archive line {line_number}: {exc}") from exc

                    if fact is None:
                        totals["ignored"] += 1
                        continue

                    event_id = fact["event_id"]
                    fingerprint = (
                        fact["event_type"],
                        fact["company_id"],
                        fact["occurred_at"],
                        fact["payload"],
                    )
                    previous = seen.get(event_id)
                    if previous is not None:
                        if previous != fingerprint:
                            raise CommandError(
                                f"Conflicting duplicate event_id {event_id} at line {line_number}"
                            )
                        totals["duplicates"] += 1
                        continue
                    seen[event_id] = fingerprint
                    batch.append((line_number, fact))
                    totals["eligible"] += 1

                    if len(batch) >= batch_size:
                        self._process_batch(batch, commit, totals)
                        batch = []

                if batch:
                    self._process_batch(batch, commit, totals)
        except UnicodeDecodeError as exc:
            raise CommandError(f"Archive must be UTF-8 encoded: {exc}") from exc

        mode = "IMPORTED" if commit else "DRY RUN (no database writes)"
        self.stdout.write(self.style.SUCCESS(
            f"{mode}: read={totals['read']}, eligible={totals['eligible']}, "
            f"ignored_non_reporting={totals['ignored']}, duplicates={totals['duplicates']}, "
            f"inserted={totals['imported']}"
        ))

    @staticmethod
    def _parse_envelope(envelope):
        if not isinstance(envelope, dict):
            raise ValueError("event envelope must be a JSON object")

        event_type = envelope.get("event_type")
        if not isinstance(event_type, str) or not event_type:
            raise ValueError("event_type is required")
        if not event_type.startswith(SUPPORTED_PREFIXES):
            return None

        raw_event_id = envelope.get("event_id")
        try:
            event_id = UUID(str(raw_event_id))
        except (TypeError, ValueError, AttributeError) as exc:
            raise ValueError("event_id must be a valid UUID") from exc

        payload = envelope.get("payload")
        if not isinstance(payload, dict):
            raise ValueError("payload must be a JSON object")
        raw_company_id = payload.get("company_id")
        if isinstance(raw_company_id, bool):
            raise ValueError("payload.company_id must be a positive integer")
        try:
            company_id = int(raw_company_id)
        except (TypeError, ValueError) as exc:
            raise ValueError("payload.company_id must be a positive integer") from exc
        if company_id <= 0 or str(company_id) != str(raw_company_id):
            raise ValueError("payload.company_id must be a positive integer")

        raw_time = envelope.get("occurred_at")
        if not isinstance(raw_time, str) or not raw_time:
            raise ValueError("occurred_at is required; archive imports never invent timestamps")
        try:
            occurred_at = datetime.fromisoformat(raw_time.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValueError("occurred_at must be an ISO-8601 timestamp") from exc
        if timezone.is_naive(occurred_at):
            raise ValueError("occurred_at must include a timezone offset")

        return {
            "event_id": event_id,
            "event_type": event_type,
            "company_id": company_id,
            "occurred_at": occurred_at,
            "payload": payload,
        }

    @staticmethod
    def _assert_same(existing, fact):
        if (
            existing.event_type != fact["event_type"]
            or existing.company_id != fact["company_id"]
            or existing.occurred_at != fact["occurred_at"]
            or existing.payload != fact["payload"]
        ):
            raise CommandError(
                f"event_id {fact['event_id']} already exists with different event data"
            )

    def _process_batch(self, batch, commit, totals):
        if commit:
            with transaction.atomic():
                for _line_number, fact in batch:
                    existing = EventFact.objects.filter(event_id=fact["event_id"]).first()
                    if existing:
                        self._assert_same(existing, fact)
                        totals["duplicates"] += 1
                        continue
                    EventFact.objects.create(**fact)
                    totals["imported"] += 1
            return

        existing_by_id = {
            row.event_id: row
            for row in EventFact.objects.filter(
                event_id__in=[fact["event_id"] for _line, fact in batch]
            )
        }
        for _line_number, fact in batch:
            existing = existing_by_id.get(fact["event_id"])
            if existing:
                self._assert_same(existing, fact)
                totals["duplicates"] += 1
