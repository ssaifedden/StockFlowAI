"""Replay the event history kept by Reporting into the AI projections.

Safe to run any time and as often as needed: each event goes through the same
Inbox as the live consumer, so an event is never applied twice.
"""
import json
import time
import urllib.error
import urllib.request
from urllib.parse import urlencode

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from ai.handlers import EVENT_TYPES
from eventing.consumer import process_delivery


def fetch_page(after_id, limit):
    query = urlencode({"types": ",".join(EVENT_TYPES), "after_id": after_id, "limit": limit})
    request = urllib.request.Request(
        f"{settings.REPORTING_SERVICE_URL}/api/reports/internal/facts/?{query}",
        headers={"X-Service-Token": settings.AUTH_SERVICE_SHARED_SECRET},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.loads(response.read().decode())


class Command(BaseCommand):
    help = "Load past inventory and purchasing events from Reporting into the AI projections."

    def add_arguments(self, parser):
        parser.add_argument("--page-size", type=int, default=500)
        parser.add_argument("--retries", type=int, default=10, help="Wait for Reporting to start (5 s apart).")

    def handle(self, *args, page_size, retries, **options):
        if not settings.AUTH_SERVICE_SHARED_SECRET:
            raise CommandError("AUTH_SERVICE_SHARED_SECRET is not configured.")
        after_id, applied, seen = 0, 0, 0
        while True:
            for attempt in range(retries + 1):
                try:
                    page = fetch_page(after_id, page_size)
                    break
                except (urllib.error.URLError, TimeoutError) as exc:
                    if attempt == retries:
                        raise CommandError(f"Reporting is unavailable: {exc}") from exc
                    time.sleep(5)
            for fact in page["results"]:
                seen += 1
                envelope = {
                    "event_id": fact["event_id"],
                    "event_type": fact["event_type"],
                    "occurred_at": fact["occurred_at"],
                    "payload": fact["payload"],
                }
                if process_delivery(json.dumps(envelope).encode()):
                    applied += 1
            if page["next_after_id"] is None:
                break
            after_id = page["next_after_id"]
        self.stdout.write(f"Backfill done: {seen} events read, {applied} applied, {seen - applied} already known.")
