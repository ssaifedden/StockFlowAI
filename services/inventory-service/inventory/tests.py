from decimal import Decimal
from unittest.mock import patch

from django.test import SimpleTestCase, TestCase, override_settings
from rest_framework.test import APIClient

from eventing.models import OutboxEvent
from inventory.models import (
    StockBalance,
    StockCount,
    StockCountItem,
    StockMovement,
    StockOperation,
    StockTransfer,
    Warehouse,
)
from inventory.services import stock_out_many
from stockflow_common.authentication import Principal

API = "/api/inventory"
READ = "VIEW_STOCK"
WRITE_STOCK = "MANAGE_STOCK"
WRITE_WAREHOUSES = "MANAGE_WAREHOUSES"
ALL_PERMISSIONS = (READ, WRITE_STOCK, WRITE_WAREHOUSES)
COMPANY_A = 1
COMPANY_B = 2


def make_principal(company_id=COMPANY_A, permissions=ALL_PERMISSIONS, user_id=10):
    return Principal(
        user_id,
        company_id,
        f"user{user_id}@example.test",
        "Test User",
        ("ADMIN",),
        frozenset(permissions),
    )


def make_client(principal=None):
    client = APIClient()
    if principal is not None:
        client.force_authenticate(user=principal)
    return client


def inventory_events(event_type=None):
    """Domain outbox rows (the audit middleware also writes ``audit.*`` rows)."""
    rows = OutboxEvent.objects.filter(event_type__startswith="inventory.")
    if event_type:
        rows = rows.filter(event_type=event_type)
    return rows


class ServiceHealthTests(SimpleTestCase):
    def test_health_endpoint_is_public_and_identifies_service(self):
        response = APIClient().get("/health/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["service"], "inventory-service")
        self.assertEqual(response.data["status"], "ok")


class StockOutManyTests(TestCase):
    """Sales confirmation deducts stock through stock_out_many (regression:
    a leftover monolith database alias made every call fail with HTTP 500)."""

    def setUp(self):
        self.warehouse = Warehouse.objects.create(company_id=1, name="Main", is_default=True)
        StockBalance.objects.create(company_id=1, warehouse=self.warehouse, product_id=7, quantity=Decimal("10"))

    @patch("inventory.services.validate_product_belongs_to_company")
    def test_deducts_balances_and_records_movements_once(self, _validate):
        args = dict(company_id=1, warehouse_id=self.warehouse.pk,
                    items=[{"product_id": 7, "quantity": "4.000"}], idempotency_key="sale-1")
        operation, movements, created = stock_out_many(**args)
        self.assertTrue(created)
        self.assertEqual(len(movements), 1)
        self.assertEqual(StockBalance.objects.get(product_id=7).quantity, Decimal("6"))

        _op, _movements, created_again = stock_out_many(**args)
        self.assertFalse(created_again)
        self.assertEqual(StockBalance.objects.get(product_id=7).quantity, Decimal("6"))
        self.assertEqual(StockMovement.objects.filter(operation=operation).count(), 1)


class InventoryAPITestCase(TestCase):
    """Shared fixtures: two companies, each with a default warehouse.
    Catalog product validation is patched out (it is an HTTP call)."""

    def setUp(self):
        patcher = patch("inventory.services.validate_product_belongs_to_company")
        self.validate_product = patcher.start()
        self.addCleanup(patcher.stop)

        self.main = Warehouse.objects.create(company_id=COMPANY_A, name="Main", is_default=True)
        self.annex = Warehouse.objects.create(company_id=COMPANY_A, name="Annex")
        self.other_company_wh = Warehouse.objects.create(company_id=COMPANY_B, name="B Main", is_default=True)
        self.client = make_client(make_principal())

    def balance(self, warehouse, product_id):
        row = StockBalance.objects.filter(warehouse=warehouse, product_id=product_id).first()
        return row.quantity if row else None

    def seed(self, warehouse, product_id, quantity, company_id=None):
        return StockBalance.objects.create(
            company_id=company_id or warehouse.company_id,
            warehouse=warehouse,
            product_id=product_id,
            quantity=Decimal(quantity),
        )


class WarehouseAPITests(InventoryAPITestCase):
    """Warehouse CRUD, soft delete and the one-active-default-per-company rule."""

    def test_create_warehouse_uses_authenticated_company_not_body(self):
        response = self.client.post(
            f"{API}/warehouses/",
            {"name": "Depot", "address": "Casablanca", "company_id": COMPANY_B},
            format="json",
        )

        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["company_id"], COMPANY_A)
        self.assertEqual(Warehouse.objects.get(pk=response.data["id"]).company_id, COMPANY_A)

    def test_list_returns_only_active_warehouses_of_own_company(self):
        Warehouse.objects.create(company_id=COMPANY_A, name="Closed", is_active=False)

        response = self.client.get(f"{API}/warehouses/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(sorted(w["name"] for w in response.data), ["Annex", "Main"])

    def test_update_warehouse_name(self):
        response = self.client.patch(f"{API}/warehouses/{self.annex.pk}/", {"name": "Annex 2"}, format="json")

        self.assertEqual(response.status_code, 200, response.data)
        self.annex.refresh_from_db()
        self.assertEqual(self.annex.name, "Annex 2")

    def test_second_active_default_warehouse_is_refused_on_create_and_update(self):
        create = self.client.post(f"{API}/warehouses/", {"name": "Second", "is_default": True}, format="json")
        update = self.client.patch(f"{API}/warehouses/{self.annex.pk}/", {"is_default": True}, format="json")

        self.assertEqual(create.status_code, 400)
        self.assertIn("is_default", create.data)
        self.assertEqual(update.status_code, 400)
        self.assertIn("is_default", update.data)
        self.assertEqual(
            Warehouse.objects.filter(company_id=COMPANY_A, is_default=True, is_active=True).count(), 1
        )

    def test_another_company_default_does_not_block_own_default(self):
        Warehouse.objects.filter(pk=self.main.pk).update(is_default=False)

        response = self.client.patch(f"{API}/warehouses/{self.annex.pk}/", {"is_default": True}, format="json")

        self.assertEqual(response.status_code, 200, response.data)

    def test_delete_deactivates_warehouse_instead_of_deleting(self):
        response = self.client.delete(f"{API}/warehouses/{self.annex.pk}/")

        self.assertEqual(response.status_code, 204)
        self.annex.refresh_from_db()
        self.assertFalse(self.annex.is_active)


class StockBalanceAndMovementListTests(InventoryAPITestCase):
    """Read endpoints filter by warehouse/product/date and never leak other companies."""

    def setUp(self):
        super().setUp()
        self.seed(self.main, 1, "5")
        self.seed(self.main, 2, "8")
        self.seed(self.annex, 1, "3")
        self.seed(self.other_company_wh, 1, "99")

    def test_balances_are_scoped_to_company_and_filterable(self):
        all_rows = self.client.get(f"{API}/stock-balances/")
        by_warehouse = self.client.get(f"{API}/stock-balances/", {"warehouse_id": self.main.pk})
        by_product = self.client.get(f"{API}/stock-balances/", {"product_id": 1})

        self.assertEqual(all_rows.status_code, 200)
        self.assertEqual(len(all_rows.data), 3)
        self.assertTrue(all(row["company_id"] == COMPANY_A for row in all_rows.data))
        self.assertEqual({row["product_id"] for row in by_warehouse.data}, {1, 2})
        self.assertEqual({row["warehouse"] for row in by_product.data}, {self.main.pk, self.annex.pk})

    def test_filtering_by_another_company_warehouse_returns_nothing(self):
        response = self.client.get(f"{API}/stock-balances/", {"warehouse_id": self.other_company_wh.pk})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, [])

    def test_invalid_filters_are_rejected(self):
        self.assertEqual(self.client.get(f"{API}/stock-balances/", {"warehouse_id": "abc"}).status_code, 400)
        self.assertEqual(self.client.get(f"{API}/stock-balances/", {"product_id": "0"}).status_code, 400)
        self.assertEqual(
            self.client.get(f"{API}/stock-movements/", {"date_from": "2026-02-01", "date_to": "2026-01-01"}).status_code,
            400,
        )

    def test_movements_list_is_company_scoped_and_filterable(self):
        self.client.post(f"{API}/stock-in/", {"warehouse_id": self.main.pk, "product_id": 1, "quantity": "1"}, format="json")
        self.client.post(f"{API}/stock-in/", {"warehouse_id": self.annex.pk, "product_id": 2, "quantity": "1"}, format="json")
        StockMovement.objects.create(
            company_id=COMPANY_B, warehouse=self.other_company_wh, product_id=1, movement_type="IN",
            quantity=Decimal("1"), quantity_before=Decimal("98"), quantity_after=Decimal("99"),
        )

        all_rows = self.client.get(f"{API}/stock-movements/")
        by_product = self.client.get(f"{API}/stock-movements/", {"product_id": 2})

        self.assertEqual(len(all_rows.data), 2)
        self.assertTrue(all(row["company_id"] == COMPANY_A for row in all_rows.data))
        self.assertEqual([row["warehouse"] for row in by_product.data], [self.annex.pk])

    def test_low_stock_lists_only_balances_at_or_below_minimum(self):
        StockBalance.objects.filter(warehouse=self.main, product_id=1).update(minimum_stock=Decimal("5"))
        StockBalance.objects.filter(warehouse=self.main, product_id=2).update(minimum_stock=Decimal("2"))

        response = self.client.get(f"{API}/low-stock/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual([(row["warehouse"], row["product_id"]) for row in response.data], [(self.main.pk, 1)])


class StockInOutAdjustmentTests(InventoryAPITestCase):
    """Single-product stock in / out / adjustment move balances, record movements and publish events."""

    def test_stock_in_creates_balance_movement_and_outbox_event(self):
        response = self.client.post(
            f"{API}/stock-in/",
            {"warehouse_id": self.main.pk, "product_id": 5, "quantity": "12.500", "reference": "PO-1"},
            format="json",
        )

        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(self.balance(self.main, 5), Decimal("12.500"))
        movement = StockMovement.objects.get(pk=response.data["id"])
        self.assertEqual(
            (movement.movement_type, movement.quantity_before, movement.quantity_after, movement.created_by),
            ("IN", Decimal("0"), Decimal("12.500"), 10),
        )
        event = inventory_events("inventory.stock_in.completed").get()
        self.assertEqual(event.aggregate_id, str(movement.pk))
        self.assertEqual(event.payload["company_id"], COMPANY_A)
        self.assertEqual(event.payload["quantity"], "12.500")
        self.assertEqual(event.payload["reference"], "PO-1")
        self.validate_product.assert_called_once_with(company_id=COMPANY_A, product_id=5)

    def test_stock_out_deducts_and_records_movement_and_event(self):
        self.seed(self.main, 5, "10")

        response = self.client.post(
            f"{API}/stock-out/", {"warehouse_id": self.main.pk, "product_id": 5, "quantity": "4"}, format="json"
        )

        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(self.balance(self.main, 5), Decimal("6"))
        movement = StockMovement.objects.get()
        self.assertEqual((movement.movement_type, movement.quantity_after), ("OUT", Decimal("6")))
        self.assertEqual(inventory_events("inventory.stock_out.completed").count(), 1)

    def test_stock_out_with_insufficient_stock_is_refused_without_writes(self):
        self.seed(self.main, 5, "3")

        response = self.client.post(
            f"{API}/stock-out/", {"warehouse_id": self.main.pk, "product_id": 5, "quantity": "4"}, format="json"
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("Insufficient stock", str(response.data["detail"]))
        self.assertEqual(self.balance(self.main, 5), Decimal("3"))
        self.assertFalse(StockMovement.objects.exists())
        self.assertFalse(inventory_events().exists())

    def test_stock_out_without_any_balance_is_refused(self):
        response = self.client.post(
            f"{API}/stock-out/", {"warehouse_id": self.main.pk, "product_id": 5, "quantity": "1"}, format="json"
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("No stock balance", str(response.data["detail"]))

    def test_adjustment_sets_new_quantity_and_records_absolute_difference(self):
        self.seed(self.main, 5, "10")

        response = self.client.post(
            f"{API}/stock-adjustment/", {"warehouse_id": self.main.pk, "product_id": 5, "new_quantity": "7"}, format="json"
        )

        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(self.balance(self.main, 5), Decimal("7"))
        movement = StockMovement.objects.get()
        self.assertEqual(
            (movement.movement_type, movement.quantity, movement.quantity_before, movement.quantity_after),
            ("ADJUSTMENT", Decimal("3"), Decimal("10"), Decimal("7")),
        )
        event = inventory_events("inventory.stock_adjustment.completed").get()
        self.assertEqual(event.payload["delta"], "-3.000")

    def test_adjustment_to_unchanged_quantity_is_refused(self):
        self.seed(self.main, 5, "10")

        response = self.client.post(
            f"{API}/stock-adjustment/", {"warehouse_id": self.main.pk, "product_id": 5, "new_quantity": "10"}, format="json"
        )

        self.assertEqual(response.status_code, 400)
        self.assertFalse(StockMovement.objects.exists())

    def test_non_positive_and_over_precise_quantities_are_rejected(self):
        for quantity in ("0", "-1", "1.0001"):
            with self.subTest(quantity=quantity):
                response = self.client.post(
                    f"{API}/stock-in/",
                    {"warehouse_id": self.main.pk, "product_id": 5, "quantity": quantity},
                    format="json",
                )
                self.assertEqual(response.status_code, 400)
        self.assertFalse(StockBalance.objects.filter(product_id=5).exists())

    def test_catalog_rejection_stops_operation(self):
        from django.core.exceptions import ValidationError

        self.validate_product.side_effect = ValidationError("Product not found, inactive, or outside this company.")

        response = self.client.post(
            f"{API}/stock-in/", {"warehouse_id": self.main.pk, "product_id": 5, "quantity": "1"}, format="json"
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("Product not found", str(response.data["detail"]))
        self.assertFalse(StockBalance.objects.exists())


class StockOutManyAPITests(InventoryAPITestCase):
    """Multi-line stock out is all-or-nothing and idempotent per company key."""

    def setUp(self):
        super().setUp()
        self.seed(self.main, 1, "10")
        self.seed(self.main, 2, "2")

    def post(self, items, key="sale-42", **extra):
        payload = {"warehouse_id": self.main.pk, "idempotency_key": key, "items": items, **extra}
        return self.client.post(f"{API}/stock-out-many/", payload, format="json")

    def test_success_then_identical_retry_changes_nothing(self):
        items = [{"product_id": 1, "quantity": "3"}, {"product_id": 2, "quantity": "1"}]

        first = self.post(items)
        second = self.post(items)

        self.assertEqual(first.status_code, 201, first.data)
        self.assertTrue(first.data["created"])
        self.assertEqual(second.status_code, 200)
        self.assertFalse(second.data["created"])
        self.assertEqual(second.data["operation_id"], first.data["operation_id"])
        self.assertEqual(self.balance(self.main, 1), Decimal("7"))
        self.assertEqual(self.balance(self.main, 2), Decimal("1"))
        self.assertEqual(StockMovement.objects.count(), 2)
        event = inventory_events("inventory.stock_out.completed").get()
        self.assertEqual(event.aggregate_type, "StockOperation")
        self.assertEqual(event.payload["idempotency_key"], "sale-42")
        self.assertEqual(len(event.payload["items"]), 2)

    def test_one_insufficient_line_rolls_back_every_line(self):
        response = self.post([{"product_id": 1, "quantity": "3"}, {"product_id": 2, "quantity": "5"}])

        self.assertEqual(response.status_code, 400)
        self.assertIn("Insufficient stock for product 2", str(response.data["detail"]))
        self.assertEqual(self.balance(self.main, 1), Decimal("10"))
        self.assertEqual(self.balance(self.main, 2), Decimal("2"))
        self.assertFalse(StockMovement.objects.exists())
        self.assertFalse(StockOperation.objects.exists())
        self.assertFalse(inventory_events().exists())

    def test_reusing_key_with_different_payload_is_refused(self):
        self.post([{"product_id": 1, "quantity": "3"}])

        response = self.post([{"product_id": 1, "quantity": "4"}])

        self.assertEqual(response.status_code, 400)
        self.assertIn("Idempotency key already used", str(response.data["detail"]))
        self.assertEqual(self.balance(self.main, 1), Decimal("7"))

    def test_duplicate_products_are_rejected_by_validation(self):
        response = self.post([{"product_id": 1, "quantity": "1"}, {"product_id": 1, "quantity": "1"}])

        self.assertEqual(response.status_code, 400)
        self.assertIn("items", response.data)


class StockTransferAPITests(InventoryAPITestCase):
    """Transfers move stock between two warehouses of the same company atomically."""

    def setUp(self):
        super().setUp()
        self.seed(self.main, 1, "10")

    def post(self, destination=None, quantity="4", key="tr-1", source=None):
        return self.client.post(
            f"{API}/transfers/",
            {
                "source_warehouse_id": (source or self.main).pk,
                "destination_warehouse_id": (destination or self.annex).pk,
                "idempotency_key": key,
                "items": [{"product_id": 1, "quantity": quantity}],
            },
            format="json",
        )

    def test_transfer_moves_both_balances_and_records_both_movements(self):
        response = self.post()

        self.assertEqual(response.status_code, 201, response.data)
        self.assertTrue(response.data["created"])
        self.assertEqual(self.balance(self.main, 1), Decimal("6"))
        self.assertEqual(self.balance(self.annex, 1), Decimal("4"))
        transfer_id = response.data["transfer"]["id"]
        out_mv = StockMovement.objects.get(warehouse=self.main, movement_type="OUT")
        in_mv = StockMovement.objects.get(warehouse=self.annex, movement_type="IN")
        self.assertEqual(out_mv.reference, f"TRANSFER-{transfer_id}-OUT")
        self.assertEqual(in_mv.reference, f"TRANSFER-{transfer_id}-IN")
        self.assertEqual((in_mv.quantity_before, in_mv.quantity_after), (Decimal("0"), Decimal("4")))
        event = inventory_events("inventory.stock_transfer.completed").get()
        self.assertEqual(event.payload["source_warehouse_id"], self.main.pk)
        self.assertEqual(event.payload["destination_warehouse_id"], self.annex.pk)

    def test_repeated_transfer_with_same_key_changes_nothing(self):
        first = self.post()
        second = self.post()

        self.assertEqual(second.status_code, 200)
        self.assertFalse(second.data["created"])
        self.assertEqual(second.data["transfer"]["id"], first.data["transfer"]["id"])
        self.assertEqual(self.balance(self.main, 1), Decimal("6"))
        self.assertEqual(StockMovement.objects.count(), 2)
        self.assertEqual(inventory_events("inventory.stock_transfer.completed").count(), 1)

    def test_transfer_to_same_warehouse_is_refused(self):
        response = self.post(destination=self.main)

        self.assertEqual(response.status_code, 400)
        self.assertIn("destination_warehouse_id", response.data)
        self.assertFalse(StockTransfer.objects.exists())

    def test_insufficient_source_stock_leaves_no_partial_writes(self):
        response = self.post(quantity="11")

        self.assertEqual(response.status_code, 400)
        self.assertIn("Insufficient stock", str(response.data["detail"]))
        self.assertEqual(self.balance(self.main, 1), Decimal("10"))
        self.assertIsNone(self.balance(self.annex, 1))  # destination row creation was rolled back
        self.assertFalse(StockTransfer.objects.exists())
        self.assertFalse(StockMovement.objects.exists())

    def test_list_returns_company_transfers(self):
        self.post()

        response = self.client.get(f"{API}/transfers/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(response.data[0]["items"][0]["product_id"], 1)


class StockCountAPITests(InventoryAPITestCase):
    """A physical count records variances and adjusts balances to the counted quantity."""

    def setUp(self):
        super().setUp()
        self.seed(self.main, 1, "10")
        self.seed(self.main, 2, "5")

    def post(self, items, key="count-1"):
        return self.client.post(
            f"{API}/stock-counts/",
            {"warehouse_id": self.main.pk, "idempotency_key": key, "items": items},
            format="json",
        )

    def test_count_adjusts_only_items_with_variance(self):
        response = self.post([
            {"product_id": 1, "counted_quantity": "8"},
            {"product_id": 2, "counted_quantity": "5"},
            {"product_id": 3, "counted_quantity": "2"},
        ])

        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(self.balance(self.main, 1), Decimal("8"))
        self.assertEqual(self.balance(self.main, 2), Decimal("5"))
        self.assertEqual(self.balance(self.main, 3), Decimal("2"))
        variances = dict(StockCountItem.objects.values_list("product_id", "variance"))
        self.assertEqual(variances, {1: Decimal("-2"), 2: Decimal("0"), 3: Decimal("2")})
        adjustments = StockMovement.objects.filter(movement_type="ADJUSTMENT")
        self.assertEqual(sorted(adjustments.values_list("product_id", "quantity")), [(1, Decimal("2")), (3, Decimal("2"))])
        event = inventory_events("inventory.stock_count.completed").get()
        self.assertEqual(len(event.payload["items"]), 3)

    def test_repeated_count_with_same_key_changes_nothing(self):
        items = [{"product_id": 1, "counted_quantity": "8"}]
        first = self.post(items)
        second = self.post(items)

        self.assertEqual(second.status_code, 200)
        self.assertFalse(second.data["created"])
        self.assertEqual(second.data["stock_count"]["id"], first.data["stock_count"]["id"])
        self.assertEqual(StockCount.objects.count(), 1)
        self.assertEqual(StockMovement.objects.count(), 1)
        self.assertEqual(inventory_events("inventory.stock_count.completed").count(), 1)

    def test_reusing_count_key_with_different_data_is_refused(self):
        self.post([{"product_id": 1, "counted_quantity": "8"}])

        response = self.post([{"product_id": 1, "counted_quantity": "6"}])

        self.assertEqual(response.status_code, 400)
        self.assertEqual(self.balance(self.main, 1), Decimal("8"))


class TenantIsolationTests(InventoryAPITestCase):
    """Company A can neither see nor move company B's warehouses and stock."""

    def setUp(self):
        super().setUp()
        self.seed(self.other_company_wh, 1, "50")

    def test_cannot_read_update_or_delete_other_company_warehouse(self):
        url = f"{API}/warehouses/{self.other_company_wh.pk}/"

        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.client.patch(url, {"name": "Hijacked"}, format="json").status_code, 404)
        self.assertEqual(self.client.delete(url).status_code, 404)
        self.other_company_wh.refresh_from_db()
        self.assertEqual(self.other_company_wh.name, "B Main")
        self.assertTrue(self.other_company_wh.is_active)

    def test_cannot_move_stock_in_other_company_warehouse(self):
        target = {"warehouse_id": self.other_company_wh.pk, "product_id": 1}
        calls = [
            ("stock-in/", {**target, "quantity": "1"}),
            ("stock-out/", {**target, "quantity": "1"}),
            ("stock-adjustment/", {**target, "new_quantity": "0"}),
            ("stock-out-many/", {"warehouse_id": self.other_company_wh.pk, "idempotency_key": "x",
                                 "items": [{"product_id": 1, "quantity": "1"}]}),
            ("stock-counts/", {"warehouse_id": self.other_company_wh.pk, "idempotency_key": "y",
                               "items": [{"product_id": 1, "counted_quantity": "0"}]}),
        ]
        for path, body in calls:
            with self.subTest(path=path):
                response = self.client.post(f"{API}/{path}", body, format="json")
                self.assertEqual(response.status_code, 400)
                self.assertIn("Warehouse not found", str(response.data["detail"]))
        self.assertEqual(self.balance(self.other_company_wh, 1), Decimal("50"))
        self.assertFalse(StockMovement.objects.exists())

    def test_cannot_transfer_out_of_or_into_other_company_warehouse(self):
        self.seed(self.main, 1, "10")
        for source, destination in ((self.other_company_wh, self.main), (self.main, self.other_company_wh)):
            with self.subTest(source=source.name, destination=destination.name):
                response = self.client.post(
                    f"{API}/transfers/",
                    {"source_warehouse_id": source.pk, "destination_warehouse_id": destination.pk,
                     "idempotency_key": f"t-{source.pk}", "items": [{"product_id": 1, "quantity": "1"}]},
                    format="json",
                )
                self.assertEqual(response.status_code, 400)
        self.assertEqual(self.balance(self.other_company_wh, 1), Decimal("50"))
        self.assertEqual(self.balance(self.main, 1), Decimal("10"))

    def test_company_id_in_body_does_not_override_authenticated_company(self):
        response = self.client.post(
            f"{API}/stock-in/",
            {"warehouse_id": self.main.pk, "product_id": 9, "quantity": "2", "company_id": COMPANY_B},
            format="json",
        )

        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(StockBalance.objects.get(product_id=9).company_id, COMPANY_A)
        self.assertEqual(StockMovement.objects.get().company_id, COMPANY_A)

    def test_idempotency_keys_are_per_company(self):
        self.seed(self.main, 1, "10")
        body = {"idempotency_key": "shared-key", "items": [{"product_id": 1, "quantity": "1"}]}
        a = self.client.post(f"{API}/stock-out-many/", {**body, "warehouse_id": self.main.pk}, format="json")
        b = make_client(make_principal(company_id=COMPANY_B, user_id=20)).post(
            f"{API}/stock-out-many/", {**body, "warehouse_id": self.other_company_wh.pk}, format="json"
        )

        self.assertEqual((a.status_code, b.status_code), (201, 201))
        self.assertEqual(self.balance(self.main, 1), Decimal("9"))
        self.assertEqual(self.balance(self.other_company_wh, 1), Decimal("49"))


class PermissionTests(InventoryAPITestCase):
    """Read endpoints need VIEW_STOCK; stock writes need MANAGE_STOCK; warehouse writes need MANAGE_WAREHOUSES."""

    def test_unauthenticated_requests_get_401(self):
        anonymous = make_client()
        for method, path in (("get", "warehouses/"), ("get", "stock-balances/"), ("post", "stock-in/")):
            with self.subTest(path=path):
                self.assertEqual(getattr(anonymous, method)(f"{API}/{path}").status_code, 401)

    def test_read_endpoints_require_view_stock(self):
        no_read = make_client(make_principal(permissions=(WRITE_STOCK, WRITE_WAREHOUSES)))
        reader = make_client(make_principal(permissions=(READ,)))
        for path in ("warehouses/", "stock-balances/", "stock-movements/", "low-stock/", "transfers/", "stock-counts/"):
            with self.subTest(path=path):
                self.assertEqual(no_read.get(f"{API}/{path}").status_code, 403)
                self.assertEqual(reader.get(f"{API}/{path}").status_code, 200)

    def test_stock_writes_require_manage_stock(self):
        reader = make_client(make_principal(permissions=(READ, WRITE_WAREHOUSES)))
        for path in ("stock-in/", "stock-out/", "stock-adjustment/", "stock-out-many/", "transfers/", "stock-counts/"):
            with self.subTest(path=path):
                self.assertEqual(reader.post(f"{API}/{path}", {}, format="json").status_code, 403)
        self.assertFalse(StockMovement.objects.exists())

    def test_warehouse_writes_require_manage_warehouses_not_manage_stock(self):
        stock_manager = make_client(make_principal(permissions=(READ, WRITE_STOCK)))
        warehouse_manager = make_client(make_principal(permissions=(WRITE_WAREHOUSES,)))

        self.assertEqual(stock_manager.post(f"{API}/warehouses/", {"name": "X"}, format="json").status_code, 403)
        self.assertEqual(stock_manager.patch(f"{API}/warehouses/{self.annex.pk}/", {"name": "X"}, format="json").status_code, 403)
        self.assertEqual(warehouse_manager.post(f"{API}/warehouses/", {"name": "X"}, format="json").status_code, 201)


@override_settings(AUTH_SERVICE_SHARED_SECRET="test-internal-token")
class InternalInventoryAPITests(InventoryAPITestCase):
    """The machine-to-machine contract requires the shared service token."""

    def test_missing_or_wrong_service_token_is_refused(self):
        anonymous = APIClient()
        url = f"{API}/internal/default-warehouse/"

        self.assertEqual(anonymous.post(url, {"company_id": COMPANY_A}, format="json").status_code, 403)
        self.assertEqual(
            anonymous.post(url, {"company_id": COMPANY_A}, format="json", HTTP_X_SERVICE_TOKEN="wrong").status_code, 403
        )

    def test_default_warehouse_lookup_is_per_company(self):
        response = APIClient().post(
            f"{API}/internal/default-warehouse/", {"company_id": COMPANY_B}, format="json",
            HTTP_X_SERVICE_TOKEN="test-internal-token",
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["warehouse_id"], self.other_company_wh.pk)
