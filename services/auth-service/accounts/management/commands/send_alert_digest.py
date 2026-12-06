"""Send the alert e-mail digest to each company's ADMIN and MANAGER users.

    python manage.py send_alert_digest                 # every company, only when something is new
    python manage.py send_alert_digest --company 1 --force
    python manage.py send_alert_digest --dry-run
    python manage.py send_alert_digest --loop --interval 3600   # the Compose worker
"""
import time

from django.core.management.base import BaseCommand
from django.db import close_old_connections

from accounts.alert_digest import companies, send_digest


class Command(BaseCommand):
    help = "E-mail each company's managers a digest of open alerts (stock, overdue invoices, sagas)."

    def add_arguments(self, parser):
        parser.add_argument("--company", type=int, help="Only this company id.")
        parser.add_argument("--force", action="store_true", help="Send even if nothing changed since the last digest.")
        parser.add_argument("--dry-run", action="store_true", help="Build the messages but send nothing.")
        parser.add_argument("--loop", action="store_true", help="Run forever, checking every --interval seconds.")
        parser.add_argument("--interval", type=int, default=3600)

    def handle(self, *args, company=None, force=False, dry_run=False, loop=False, interval=3600, **options):
        while True:
            targets = companies().filter(pk=company) if company else companies()
            for target in targets:
                try:
                    self.stdout.write(send_digest(target, force=force, dry_run=dry_run))
                except Exception as exc:  # one company must not stop the others
                    self.stderr.write(f"{target.name}: digest failed ({exc})")
            if not loop:
                return
            close_old_connections()  # long-running worker: do not keep a stale connection
            time.sleep(max(60, interval))
