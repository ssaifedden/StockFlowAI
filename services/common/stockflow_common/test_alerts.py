from datetime import date

from django.test import SimpleTestCase

from .alerts import alert, sort_alerts


class AlertShapeTests(SimpleTestCase):
    """One shape and one order for every service's alerts (docs/ALERTS_API.md)."""

    def test_sorted_by_severity_then_oldest_first_and_undated_last(self):
        alerts = [
            alert("a", "LOW_STOCK", "MEDIUM", date(2026, 12, 2), "/inventory", {}),
            alert("b", "FAILED_SAGA", "HIGH", None, "/sales", {}),
            alert("c", "OUT_OF_STOCK", "HIGH", date(2026, 12, 3), "/inventory", {}),
            alert("d", "LOW_STOCK", "MEDIUM", date(2026, 11, 1), "/inventory", {}),
            alert("e", "SUPPLIER_INVOICE_TO_REVIEW", "LOW", date(2026, 1, 1), "/purchases", {}),
        ]
        self.assertEqual([item["id"] for item in sort_alerts(alerts)], ["c", "b", "d", "a", "e"])

    def test_dates_are_serialised_and_severity_is_checked(self):
        self.assertEqual(alert("x", "LOW_STOCK", "LOW", date(2026, 12, 6), "/", {})["since"], "2026-12-06")
        with self.assertRaises(ValueError):
            alert("x", "LOW_STOCK", "CRITICAL", None, "/", {})
