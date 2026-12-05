from decimal import Decimal
from datetime import date
from types import SimpleNamespace
from unittest.mock import patch

from django.test import TestCase
from rest_framework.test import APITestCase
from rest_framework import status

from catalog.models import Category, Product
from crm.models import Supplier
from .models import PurchaseOrder, PurchaseOrderItem, GoodsReceipt, SupplierReturn
from inventory.models import StockBalance, Warehouse
from .serializers import PurchaseOrderSerializer


class PurchaseOrderSerializerTests(TestCase):
    databases = {"purchases", "catalog", "crm"}

    def setUp(self):
        self.supplier = Supplier.objects.using("crm").create(company_id=1, name="Local Supplier")
        category = Category.objects.using("catalog").create(company_id=1, name="Raw Materials")
        self.product = Product.objects.using("catalog").create(
            company_id=1, category=category, name="Steel", sku="STEEL-01",
            purchase_price=Decimal("12.00"), selling_price=Decimal("20.00"),
        )

    def payload(self):
        return {
            "supplier_id": self.supplier.pk,
            "order_number": "PO-2026-001",
            "order_date": "2026-12-02",
            "expected_delivery_date": "2026-12-10",
            "discount": "2.00",
            "items": [{"product_id": self.product.pk, "quantity": "3.000", "unit_cost": "10.00"}],
        }

    def test_create_order_snapshots_product_and_calculates_totals(self):
        serializer = PurchaseOrderSerializer(data=self.payload(), context={"company_id": 1})
        self.assertTrue(serializer.is_valid(), serializer.errors)
        order = serializer.save(company_id=1, created_by=7)
        line = order.items.using("purchases").get()
        self.assertEqual(order.subtotal, Decimal("30.00"))
        self.assertEqual(order.tax_total, Decimal("5.60"))
        self.assertEqual(order.total, Decimal("33.60"))
        self.assertEqual(line.tax_rate, Decimal("20.00"))
        self.assertEqual(line.tax_amount, Decimal("5.60"))
        self.assertEqual(line.product_name, "Steel")
        self.assertEqual(line.sku, "STEEL-01")

    def test_purchase_totals_apply_mixed_vat_rates_after_discount(self):
        serializer = PurchaseOrderSerializer()
        items = [
            {"quantity": Decimal("2.000"), "unit_cost": Decimal("100.00"), "tax_rate": Decimal("20.00")},
            {"quantity": Decimal("1.000"), "unit_cost": Decimal("50.00"), "tax_rate": Decimal("10.00")},
            {"quantity": Decimal("1.000"), "unit_cost": Decimal("25.00"), "tax_rate": Decimal("0.00")},
        ]
        totals = serializer._totals(items, Decimal("0.00"))
        self.assertEqual(totals["subtotal"], Decimal("275.00"))
        self.assertEqual(totals["tax_total"], Decimal("45.50"))
        self.assertEqual(totals["total"], Decimal("320.50"))
        self.assertEqual(
            [line["tax_amount"] for line in totals["line_tax"]],
            [Decimal("40.00"), Decimal("5.00"), Decimal("0.00")],
        )

    def test_purchase_vat_rejects_rate_above_100(self):
        serializer = PurchaseOrderSerializer()
        with self.assertRaises(Exception):
            serializer._totals(
                [{"quantity": Decimal("1"), "unit_cost": Decimal("10"), "tax_rate": Decimal("101")}],
                Decimal("0"),
            )

    def test_supplier_from_another_company_is_rejected(self):
        other = Supplier.objects.using("crm").create(company_id=2, name="Private Supplier")
        payload = self.payload()
        payload["supplier_id"] = other.pk
        serializer = PurchaseOrderSerializer(data=payload, context={"company_id": 1})
        self.assertFalse(serializer.is_valid())
        self.assertIn("supplier_id", serializer.errors)

    def test_product_from_another_company_is_rejected(self):
        other_category = Category.objects.using("catalog").create(company_id=2, name="Other Category")
        other_product = Product.objects.using("catalog").create(
            company_id=2, category=other_category, name="Private Item", sku="PRIVATE-01",
            purchase_price=Decimal("1.00"), selling_price=Decimal("2.00"),
        )
        payload = self.payload()
        payload["items"][0]["product_id"] = other_product.pk
        serializer = PurchaseOrderSerializer(data=payload, context={"company_id": 1})
        self.assertFalse(serializer.is_valid())
        self.assertIn("items", serializer.errors)

    def test_nonexistent_product_is_rejected(self):
        payload = self.payload()
        payload["items"][0]["product_id"] = 987654321

        serializer = PurchaseOrderSerializer(
            data=payload,
            context={"company_id": 1},
        )

        self.assertFalse(serializer.is_valid())
        self.assertIn("items", serializer.errors)

    def test_discount_cannot_exceed_subtotal(self):
        payload = self.payload()
        payload["discount"] = "31.00"
        serializer = PurchaseOrderSerializer(data=payload, context={"company_id": 1})
        self.assertFalse(serializer.is_valid())
        self.assertIn("discount", serializer.errors)

    def test_create_rolls_back_order_header_if_line_insert_fails(self):
        serializer = PurchaseOrderSerializer(
            data=self.payload(), context={"company_id": 1}
        )
        self.assertTrue(serializer.is_valid(), serializer.errors)

        with patch.object(PurchaseOrderItem.objects, "using") as item_using:
            item_using.return_value.bulk_create.side_effect = RuntimeError("simulated line insert failure")
            with self.assertRaises(RuntimeError):
                serializer.save(company_id=1, created_by=7)

        self.assertFalse(PurchaseOrder.objects.using("purchases").exists())


class PurchaseOrderAPITests(APITestCase):
    databases = {"default", "purchases", "catalog", "crm", "inventory"}

    def setUp(self):
        self.user = SimpleNamespace(id=7, pk=7, company_id=1, is_authenticated=True)
        self.client.force_authenticate(user=self.user)
        permission_patch = patch("accounts.permissions.HasRolePermission.has_permission", return_value=True)
        permission_patch.start()
        self.addCleanup(permission_patch.stop)
        self.supplier = Supplier.objects.using("crm").create(company_id=1, name="API Supplier")
        category = Category.objects.using("catalog").create(company_id=1, name="API Category")
        self.product = Product.objects.using("catalog").create(
            company_id=1, category=category, name="API Product", sku="API-PO-01",
            purchase_price=Decimal("5.00"), selling_price=Decimal("9.00"),
        )
        self.warehouse = Warehouse.objects.using("inventory").create(
            company_id=1, name="Main Warehouse", is_default=True
        )

    def create_payload(self):
        return {
            "supplier_id": self.supplier.pk,
            "order_number": "PO-API-001",
            "order_date": "2026-12-02",
            "items": [{"product_id": self.product.pk, "quantity": "2.000", "unit_cost": "5.00"}],
        }

    def test_create_and_list_orders_are_company_scoped(self):
        response = self.client.post("/api/purchases/orders/", self.create_payload(), format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        PurchaseOrder.objects.using("purchases").create(
            company_id=2, supplier_id=999, order_number="PO-OTHER-001", order_date=date(2026, 12, 2)
        )
        listing = self.client.get("/api/purchases/orders/")
        self.assertEqual(listing.status_code, status.HTTP_200_OK)
        self.assertEqual(len(listing.data), 1)
        self.assertEqual(listing.data[0]["company_id"], 1)

    def test_request_cannot_spoof_company_id(self):
        payload = self.create_payload()
        payload["company_id"] = 999
        response = self.client.post("/api/purchases/orders/", payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertEqual(response.data["company_id"], 1)

    def test_submit_then_approve_records_actor(self):
        response = self.client.post("/api/purchases/orders/", self.create_payload(), format="json")
        order_id = response.data["id"]
        submitted = self.client.post(f"/api/purchases/orders/{order_id}/submit/")
        self.assertEqual(submitted.status_code, status.HTTP_200_OK, submitted.data)
        self.assertEqual(submitted.data["status"], PurchaseOrder.Status.SUBMITTED)
        approved = self.client.post(f"/api/purchases/orders/{order_id}/approve/")
        self.assertEqual(approved.status_code, status.HTTP_200_OK, approved.data)
        self.assertEqual(approved.data["status"], PurchaseOrder.Status.APPROVED)
        self.assertEqual(approved.data["approved_by"], 7)

    def test_other_company_order_is_hidden(self):
        order = PurchaseOrder.objects.using("purchases").create(
            company_id=2, supplier_id=999, order_number="PO-PRIVATE-001", order_date=date(2026, 12, 2)
        )
        response = self.client.get(f"/api/purchases/orders/{order.pk}/")
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)


    def test_approved_order_can_be_cancelled_before_receipt(self):
        created = self.client.post("/api/purchases/orders/", self.create_payload(), format="json")
        order_id = created.data["id"]
        self.client.post(f"/api/purchases/orders/{order_id}/submit/")
        self.client.post(f"/api/purchases/orders/{order_id}/approve/")
        cancelled = self.client.post(f"/api/purchases/orders/{order_id}/cancel/")
        self.assertEqual(cancelled.status_code, status.HTTP_200_OK, cancelled.data)
        self.assertEqual(cancelled.data["status"], PurchaseOrder.Status.CANCELLED)

    def test_received_order_cannot_be_cancelled(self):
        order = PurchaseOrder.objects.using("purchases").create(
            company_id=1, supplier_id=self.supplier.pk, order_number="PO-RECEIVED-001",
            order_date=date(2026, 12, 2), status=PurchaseOrder.Status.RECEIVED,
        )
        response = self.client.post(f"/api/purchases/orders/{order.pk}/cancel/")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        order.refresh_from_db(using="purchases")
        self.assertEqual(order.status, PurchaseOrder.Status.RECEIVED)
    def approved_order(self):
        created = self.client.post("/api/purchases/orders/", self.create_payload(), format="json")
        self.assertEqual(created.status_code, status.HTTP_201_CREATED, created.data)
        order_id = created.data["id"]
        submitted = self.client.post(f"/api/purchases/orders/{order_id}/submit/")
        self.assertEqual(submitted.status_code, status.HTTP_200_OK, submitted.data)
        approved = self.client.post(f"/api/purchases/orders/{order_id}/approve/")
        self.assertEqual(approved.status_code, status.HTTP_200_OK, approved.data)
        return order_id, created.data["items"][0]["id"]

    def test_partial_and_final_goods_receipts_update_inventory(self):
        order_id, line_id = self.approved_order()
        first_payload = {
            "warehouse_id": self.warehouse.pk,
            "idempotency_key": "delivery-001",
            "items": [{"purchase_order_item_id": line_id, "quantity": "1.000"}],
        }
        first = self.client.post(
            f"/api/purchases/orders/{order_id}/receive/", first_payload, format="json"
        )
        self.assertEqual(first.status_code, status.HTTP_201_CREATED, first.data)
        receipt_listing = self.client.get(f"/api/purchases/orders/{order_id}/receive/")
        self.assertEqual(receipt_listing.status_code, status.HTTP_200_OK, receipt_listing.data)
        self.assertEqual(len(receipt_listing.data), 1)
        order = PurchaseOrder.objects.using("purchases").get(pk=order_id)
        self.assertEqual(order.status, PurchaseOrder.Status.PARTIALLY_RECEIVED)
        balance = StockBalance.objects.using("inventory").get(
            company_id=1, warehouse=self.warehouse, product_id=self.product.pk
        )
        self.assertEqual(balance.quantity, Decimal("1.000"))

        retry = self.client.post(
            f"/api/purchases/orders/{order_id}/receive/", first_payload, format="json"
        )
        self.assertEqual(retry.status_code, status.HTTP_200_OK, retry.data)
        balance.refresh_from_db(using="inventory")
        self.assertEqual(balance.quantity, Decimal("1.000"))

        second_payload = {
            "warehouse_id": self.warehouse.pk,
            "idempotency_key": "delivery-002",
            "items": [{"purchase_order_item_id": line_id, "quantity": "1.000"}],
        }
        second = self.client.post(
            f"/api/purchases/orders/{order_id}/receive/", second_payload, format="json"
        )
        self.assertEqual(second.status_code, status.HTTP_201_CREATED, second.data)
        order.refresh_from_db(using="purchases")
        balance.refresh_from_db(using="inventory")
        self.assertEqual(order.status, PurchaseOrder.Status.RECEIVED)
        self.assertEqual(balance.quantity, Decimal("2.000"))

    def test_receipt_cannot_exceed_outstanding_quantity(self):
        order_id, line_id = self.approved_order()
        response = self.client.post(
            f"/api/purchases/orders/{order_id}/receive/",
            {
                "warehouse_id": self.warehouse.pk,
                "idempotency_key": "too-much",
                "items": [{"purchase_order_item_id": line_id, "quantity": "3.000"}],
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(StockBalance.objects.using("inventory").exists())

    def test_receipt_rejects_warehouse_from_another_company(self):
        order_id, line_id = self.approved_order()
        foreign_warehouse = Warehouse.objects.using("inventory").create(
            company_id=2, name="Foreign Warehouse"
        )
        response = self.client.post(
            f"/api/purchases/orders/{order_id}/receive/",
            {
                "warehouse_id": foreign_warehouse.pk,
                "idempotency_key": "foreign-warehouse",
                "items": [{"purchase_order_item_id": line_id, "quantity": "1.000"}],
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(StockBalance.objects.using("inventory").exists())

    def test_supplier_return_deducts_stock_and_is_idempotent(self):
        order_id, line_id = self.approved_order()
        received = self.client.post(
            f"/api/purchases/orders/{order_id}/receive/",
            {
                "warehouse_id": self.warehouse.pk,
                "idempotency_key": "return-test-receipt",
                "items": [{"purchase_order_item_id": line_id, "quantity": "2.000"}],
            },
            format="json",
        )
        self.assertEqual(received.status_code, status.HTTP_201_CREATED, received.data)
        from .models import GoodsReceiptItem
        receipt_item = GoodsReceiptItem.objects.using("purchases").get(
            receipt_id=received.data["id"]
        )
        payload = {
            "return_number": "PR-API-001",
            "warehouse_id": self.warehouse.pk,
            "reason": "Damaged packaging",
            "idempotency_key": "supplier-return-001",
            "items": [{"goods_receipt_item_id": receipt_item.pk, "quantity": "1.000"}],
        }
        returned = self.client.post(
            f"/api/purchases/orders/{order_id}/returns/", payload, format="json"
        )
        self.assertEqual(returned.status_code, status.HTTP_201_CREATED, returned.data)
        self.assertEqual(returned.data["status"], "PENDING_APPROVAL")
        return_listing = self.client.get(f"/api/purchases/orders/{order_id}/returns/")
        self.assertEqual(return_listing.status_code, status.HTTP_200_OK, return_listing.data)
        self.assertEqual(len(return_listing.data), 1)
        balance = StockBalance.objects.using("inventory").get(
            company_id=1, warehouse=self.warehouse, product_id=self.product.pk
        )
        self.assertEqual(balance.quantity, Decimal("2.000"))

        approved = self.client.post(
            f"/api/purchases/orders/{order_id}/returns/{returned.data['id']}/approve/"
        )
        self.assertEqual(approved.status_code, status.HTTP_200_OK, approved.data)
        self.assertEqual(approved.data["status"], "COMPLETED")
        self.assertEqual(approved.data["approved_by"], 7)
        balance.refresh_from_db(using="inventory")
        self.assertEqual(balance.quantity, Decimal("1.000"))

        retry = self.client.post(
            f"/api/purchases/orders/{order_id}/returns/", payload, format="json"
        )
        self.assertEqual(retry.status_code, status.HTTP_200_OK, retry.data)
        balance.refresh_from_db(using="inventory")
        self.assertEqual(balance.quantity, Decimal("1.000"))


    def test_pending_supplier_return_can_be_cancelled_and_releases_reserved_quantity(self):
        order_id, line_id = self.approved_order()
        received = self.client.post(
            f"/api/purchases/orders/{order_id}/receive/",
            {
                "warehouse_id": self.warehouse.pk,
                "idempotency_key": "cancel-return-receipt",
                "items": [{"purchase_order_item_id": line_id, "quantity": "2.000"}],
            },
            format="json",
        )
        self.assertEqual(received.status_code, status.HTTP_201_CREATED, received.data)

        from .models import GoodsReceiptItem
        receipt_item = GoodsReceiptItem.objects.using("purchases").get(
            receipt_id=received.data["id"]
        )
        first = self.client.post(
            f"/api/purchases/orders/{order_id}/returns/",
            {
                "return_number": "PR-CANCEL-001",
                "warehouse_id": self.warehouse.pk,
                "reason": "Incorrect item",
                "idempotency_key": "supplier-return-cancel-001",
                "items": [{"goods_receipt_item_id": receipt_item.pk, "quantity": "1.000"}],
            },
            format="json",
        )
        self.assertEqual(first.status_code, status.HTTP_201_CREATED, first.data)

        cancelled = self.client.post(
            f"/api/purchases/orders/{order_id}/returns/{first.data['id']}/cancel/"
        )
        self.assertEqual(cancelled.status_code, status.HTTP_200_OK, cancelled.data)
        self.assertEqual(cancelled.data["status"], "CANCELLED")

        second = self.client.post(
            f"/api/purchases/orders/{order_id}/returns/",
            {
                "return_number": "PR-CANCEL-002",
                "warehouse_id": self.warehouse.pk,
                "reason": "Corrected return request",
                "idempotency_key": "supplier-return-cancel-002",
                "items": [{"goods_receipt_item_id": receipt_item.pk, "quantity": "2.000"}],
            },
            format="json",
        )
        self.assertEqual(second.status_code, status.HTTP_201_CREATED, second.data)

        approved = self.client.post(
            f"/api/purchases/orders/{order_id}/returns/{second.data['id']}/approve/"
        )
        self.assertEqual(approved.status_code, status.HTTP_200_OK, approved.data)
        self.assertEqual(approved.data["status"], "COMPLETED")

        balance = StockBalance.objects.using("inventory").get(
            company_id=1, warehouse=self.warehouse, product_id=self.product.pk
        )
        self.assertEqual(balance.quantity, Decimal("0.000"))

    def test_supplier_return_cannot_exceed_unreturned_received_quantity(self):
        order_id, line_id = self.approved_order()
        received = self.client.post(
            f"/api/purchases/orders/{order_id}/receive/",
            {
                "warehouse_id": self.warehouse.pk,
                "idempotency_key": "return-over-receipt",
                "items": [{"purchase_order_item_id": line_id, "quantity": "2.000"}],
            },
            format="json",
        )
        self.assertEqual(received.status_code, status.HTTP_201_CREATED, received.data)
        from .models import GoodsReceiptItem
        receipt_item = GoodsReceiptItem.objects.using("purchases").get(receipt_id=received.data["id"])
        response = self.client.post(
            f"/api/purchases/orders/{order_id}/returns/",
            {
                "return_number": "PR-OVER-001",
                "warehouse_id": self.warehouse.pk,
                "reason": "Return too much",
                "idempotency_key": "supplier-return-over",
                "items": [{"goods_receipt_item_id": receipt_item.pk, "quantity": "3.000"}],
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        balance = StockBalance.objects.using("inventory").get(
            company_id=1, warehouse=self.warehouse, product_id=self.product.pk
        )
        self.assertEqual(balance.quantity, Decimal("2.000"))

    def test_supplier_return_requires_original_receipt_warehouse(self):
        order_id, line_id = self.approved_order()
        received = self.client.post(
            f"/api/purchases/orders/{order_id}/receive/",
            {
                "warehouse_id": self.warehouse.pk,
                "idempotency_key": "return-warehouse-receipt",
                "items": [{"purchase_order_item_id": line_id, "quantity": "2.000"}],
            },
            format="json",
        )
        from .models import GoodsReceiptItem
        receipt_item = GoodsReceiptItem.objects.using("purchases").get(receipt_id=received.data["id"])
        other_warehouse = Warehouse.objects.using("inventory").create(company_id=1, name="Second Warehouse")
        response = self.client.post(
            f"/api/purchases/orders/{order_id}/returns/",
            {
                "return_number": "PR-WH-001",
                "warehouse_id": other_warehouse.pk,
                "reason": "Wrong warehouse",
                "idempotency_key": "supplier-return-warehouse",
                "items": [{"goods_receipt_item_id": receipt_item.pk, "quantity": "1.000"}],
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)


    def test_receipt_recovers_when_inventory_commits_before_purchase_transaction_fails(self):
        from django.core.exceptions import ValidationError as DjangoValidationError
        from inventory.models import StockMovement, StockOperation
        from inventory.services import stock_in_many as real_stock_in_many
        from purchases.models import GoodsReceipt

        order_id, line_id = self.approved_order()
        payload = {
            "warehouse_id": self.warehouse.pk,
            "idempotency_key": "receipt-crash-window-001",
            "items": [{"purchase_order_item_id": line_id, "quantity": "2.000"}],
        }
        attempts = {"count": 0}

        def commit_inventory_then_fail(**kwargs):
            result = real_stock_in_many(**kwargs)
            attempts["count"] += 1
            if attempts["count"] == 1:
                raise DjangoValidationError("Simulated failure after inventory commit")
            return result

        with patch("inventory.services.stock_in_many", side_effect=commit_inventory_then_fail):
            first = self.client.post(
                f"/api/purchases/orders/{order_id}/receive/", payload, format="json"
            )
            self.assertEqual(first.status_code, status.HTTP_400_BAD_REQUEST)
            self.assertFalse(GoodsReceipt.objects.using("purchases").exists())
            self.assertEqual(
                StockOperation.objects.using("inventory").filter(
                    company_id=1, idempotency_key__startswith="purchase-receipt-"
                ).count(),
                1,
            )
            retry = self.client.post(
                f"/api/purchases/orders/{order_id}/receive/", payload, format="json"
            )

        self.assertEqual(retry.status_code, status.HTTP_201_CREATED, retry.data)
        self.assertEqual(GoodsReceipt.objects.using("purchases").count(), 1)
        balance = StockBalance.objects.using("inventory").get(
            company_id=1, warehouse=self.warehouse, product_id=self.product.pk
        )
        self.assertEqual(balance.quantity, Decimal("2.000"))
        self.assertEqual(
            StockMovement.objects.using("inventory").filter(
                reference__startswith="PURCHASE:"
            ).count(),
            1,
        )

    def test_supplier_return_approval_recovers_after_inventory_commit(self):
        from django.core.exceptions import ValidationError as DjangoValidationError
        from inventory.models import StockMovement
        from inventory.services import stock_out_many as real_stock_out_many
        from purchases.models import GoodsReceiptItem, SupplierReturn

        order_id, line_id = self.approved_order()
        received = self.client.post(
            f"/api/purchases/orders/{order_id}/receive/",
            {
                "warehouse_id": self.warehouse.pk,
                "idempotency_key": "return-crash-window-receipt",
                "items": [{"purchase_order_item_id": line_id, "quantity": "2.000"}],
            },
            format="json",
        )
        self.assertEqual(received.status_code, status.HTTP_201_CREATED, received.data)
        receipt_item = GoodsReceiptItem.objects.using("purchases").get(
            receipt_id=received.data["id"]
        )
        created_return = self.client.post(
            f"/api/purchases/orders/{order_id}/returns/",
            {
                "return_number": "PR-CRASH-001",
                "warehouse_id": self.warehouse.pk,
                "reason": "Damaged item",
                "idempotency_key": "supplier-return-crash-001",
                "items": [{"goods_receipt_item_id": receipt_item.pk, "quantity": "1.000"}],
            },
            format="json",
        )
        self.assertEqual(created_return.status_code, status.HTTP_201_CREATED, created_return.data)
        return_id = created_return.data["id"]
        attempts = {"count": 0}

        def commit_inventory_then_fail(**kwargs):
            result = real_stock_out_many(**kwargs)
            attempts["count"] += 1
            if attempts["count"] == 1:
                raise DjangoValidationError("Simulated failure after inventory commit")
            return result

        with patch("inventory.services.stock_out_many", side_effect=commit_inventory_then_fail):
            first = self.client.post(
                f"/api/purchases/orders/{order_id}/returns/{return_id}/approve/"
            )
            self.assertEqual(first.status_code, status.HTTP_400_BAD_REQUEST)
            pending = SupplierReturn.objects.using("purchases").get(pk=return_id)
            self.assertEqual(pending.status, SupplierReturn.Status.PENDING_APPROVAL)
            retry = self.client.post(
                f"/api/purchases/orders/{order_id}/returns/{return_id}/approve/"
            )

        self.assertEqual(retry.status_code, status.HTTP_200_OK, retry.data)
        completed = SupplierReturn.objects.using("purchases").get(pk=return_id)
        self.assertEqual(completed.status, SupplierReturn.Status.COMPLETED)
        balance = StockBalance.objects.using("inventory").get(
            company_id=1, warehouse=self.warehouse, product_id=self.product.pk
        )
        self.assertEqual(balance.quantity, Decimal("1.000"))
        self.assertEqual(
            StockMovement.objects.using("inventory").filter(
                reference__startswith="SUPPLIER-RETURN:PR-CRASH-001:"
            ).count(),
            1,
        )

    def test_foreign_company_order_is_hidden_from_all_nested_actions(self):
        foreign_order = PurchaseOrder.objects.using("purchases").create(
            company_id=2,
            supplier_id=999,
            order_number="PO-FOREIGN-ACTIONS-001",
            order_date=date(2026, 12, 2),
        )
        order_id = foreign_order.pk

        requests = [
            self.client.get(f"/api/purchases/orders/{order_id}/"),
            self.client.post(f"/api/purchases/orders/{order_id}/submit/"),
            self.client.post(f"/api/purchases/orders/{order_id}/approve/"),
            self.client.post(f"/api/purchases/orders/{order_id}/cancel/"),
            self.client.get(f"/api/purchases/orders/{order_id}/receive/"),
            self.client.post(
                f"/api/purchases/orders/{order_id}/receive/",
                {
                    "warehouse_id": self.warehouse.pk,
                    "idempotency_key": "foreign-order-receipt-attempt",
                    "items": [{"purchase_order_item_id": 1, "quantity": "1.000"}],
                },
                format="json",
            ),
            self.client.get(f"/api/purchases/orders/{order_id}/returns/"),
            self.client.post(
                f"/api/purchases/orders/{order_id}/returns/",
                {
                    "return_number": "PR-FOREIGN-001",
                    "warehouse_id": self.warehouse.pk,
                    "reason": "Foreign order access test",
                    "idempotency_key": "foreign-order-return-attempt",
                    "items": [{"goods_receipt_item_id": 1, "quantity": "1.000"}],
                },
                format="json",
            ),
            self.client.post(
                f"/api/purchases/orders/{order_id}/returns/987654321/approve/"
            ),
            self.client.post(
                f"/api/purchases/orders/{order_id}/returns/987654321/cancel/"
            ),
        ]

        self.assertEqual(
            [response.status_code for response in requests],
            [status.HTTP_404_NOT_FOUND] * len(requests),
        )
        foreign_order.refresh_from_db(using="purchases")
        self.assertEqual(foreign_order.status, PurchaseOrder.Status.DRAFT)
        self.assertFalse(
            GoodsReceipt.objects.using("purchases").filter(order_id=order_id).exists()
        )
        self.assertFalse(
            SupplierReturn.objects.using("purchases").filter(order_id=order_id).exists()
        )
