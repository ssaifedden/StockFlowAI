import urllib.error
from datetime import timedelta
from io import StringIO
from unittest.mock import patch

from django.core import mail
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.utils import timezone

from accounts.alert_digest import send_digest
from accounts.models import AlertDigest, Company, Role, User, UserRole

ALERTS = {
    "inventory": [{"id": "stock-1", "type": "OUT_OF_STOCK", "severity": "HIGH", "since": "2026-12-01", "link": "/inventory",
                   "data": {"product_id": 7, "warehouse_name": "Casablanca", "quantity": "0.000", "minimum_stock": "5.000"}}],
    "sales": [{"id": "overdue-invoice-3", "type": "OVERDUE_INVOICE", "severity": "MEDIUM", "since": "2026-11-20", "link": "/payments",
               "data": {"invoice_number": "FAC-3", "customer_name": "Client <b>", "days_overdue": 16, "outstanding": "1200.00", "currency": "MAD"}}],
    "purchases": [],
}


def fake_get_json(company_id=1, down=()):
    def get(url):
        for service in down:
            if f"/api/{service}/" in url:
                raise urllib.error.URLError("down")
        if "/internal/supplier/" in url:
            return {"company_id": company_id, "name": "Atlas Composants"}
        if "/internal/product/" in url:
            return {"company_id": company_id, "name": "Ecran 24 pouces", "sku": "ZT-MON-024"}
        for service, alerts in ALERTS.items():
            if f"/api/{service}/internal/alerts/" in url:
                return {"alerts": alerts}
        raise AssertionError(url)
    return get


@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend", SERVICE_SHARED_SECRET="s")
class AlertDigestTests(TestCase):
    """Daily e-mail of open alerts to each company's ADMIN and MANAGER users."""

    def setUp(self):
        self.company = Company.objects.create(name="Zellige Test SARL", created_at=timezone.now())
        manager, employee = Role.objects.get_or_create(name="MANAGER")[0], Role.objects.get_or_create(name="EMPLOYEE")[0]
        for email, role, active in (("m@example.test", manager, True), ("e@example.test", employee, True),
                                    ("gone@example.test", manager, False)):
            user = User.objects.create_user(email, "pw-123456789", company=self.company, full_name=email, is_active=active)
            UserRole.objects.create(user=user, role=role)

    def send(self, **kwargs):
        with patch("accounts.alert_digest._get_json", side_effect=fake_get_json(self.company.pk, kwargs.pop("down", ()))):
            return send_digest(self.company, **kwargs)

    def test_sends_one_mail_to_active_managers_with_names_and_links(self):
        self.send()
        self.assertEqual(len(mail.outbox), 1)
        message = mail.outbox[0]
        self.assertEqual(message.to, ["m@example.test"])
        self.assertIn("2 alerte(s), dont 1 urgente(s)", message.subject)
        self.assertIn("Ecran 24 pouces (ZT-MON-024) en rupture à Casablanca", message.body)
        self.assertIn("Facture FAC-3 (Client <b>) échue depuis 16 jours", message.body)
        self.assertIn("http://localhost:5173/payments", message.body)
        html = message.alternatives[0][0]
        self.assertIn("Client &lt;b&gt;", html)  # escaped
        digest = AlertDigest.objects.get()
        self.assertEqual(digest.alert_ids, ["stock-1", "overdue-invoice-3"])

    def test_nothing_new_means_no_mail_until_the_daily_reminder(self):
        self.send()
        self.assertIn("nothing new", self.send())
        self.assertEqual(len(mail.outbox), 1)
        later = timezone.now() + timedelta(hours=25)
        self.send(now=later)
        self.assertEqual(len(mail.outbox), 2)

    def test_a_new_alert_triggers_a_mail(self):
        self.send()
        ALERTS["purchases"].append({"id": "supplier-invoice-1", "type": "SUPPLIER_INVOICE_TO_REVIEW", "severity": "LOW",
                                    "since": None, "link": "/purchases", "data": {"supplier_id": 4}})
        self.addCleanup(ALERTS["purchases"].clear)
        with patch("accounts.alert_digest._get_json", side_effect=fake_get_json(self.company.pk)):
            send_digest(self.company)
        self.assertEqual(len(mail.outbox), 2)
        self.assertIn("Atlas Composants", mail.outbox[1].body)

    def test_no_alerts_no_mail(self):
        with patch("accounts.alert_digest._get_json", return_value={"alerts": []}):
            send_digest(self.company)
        self.assertEqual(mail.outbox, [])

    def test_unreachable_service_is_reported_not_fatal(self):
        self.send(down=("sales",))
        self.assertIn("injoignables", mail.outbox[0].body)
        self.assertIn("sales", mail.outbox[0].body)

    def test_dry_run_sends_nothing(self):
        self.assertIn("would send", self.send(dry_run=True))
        self.assertEqual(mail.outbox, [])
        self.assertFalse(AlertDigest.objects.exists())

    def test_command_runs_for_each_company(self):
        out = StringIO()
        with patch("accounts.alert_digest._get_json", side_effect=fake_get_json(self.company.pk)):
            call_command("send_alert_digest", "--company", str(self.company.pk), stdout=out)
        self.assertIn("sent", out.getvalue())
