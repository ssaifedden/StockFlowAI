from django.test import SimpleTestCase
from rest_framework.test import APIClient


class ServiceHealthTests(SimpleTestCase):
    def test_health_endpoint_is_public_and_identifies_service(self):
        response = APIClient().get("/health/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["service"], "purchases-service")
        self.assertEqual(response.data["status"], "ok")


from datetime import date, timedelta
from decimal import Decimal
from unittest.mock import patch

from django.test import TestCase
from django.utils import timezone
from eventing.models import OutboxEvent, SagaExecution
from purchases.models import (
    GoodsReceipt, GoodsReceiptItem, PurchaseOrder, PurchaseOrderItem,
    SupplierReturn, SupplierReturnItem, SupplierInvoiceDraftLine,
)
from purchases.sagas import create_purchase_saga, execute_purchase_saga
from purchases.models import SupplierInvoiceDraft
from rest_framework.test import APIRequestFactory, force_authenticate
from purchases.views import (SupplierInvoiceDraftCreateAPIView, SupplierInvoiceDraftLinkOrderAPIView, SupplierInvoiceDraftMatchAPIView)


class PurchaseSagaTests(TestCase):
    def setUp(self):
        self.order = PurchaseOrder.objects.create(
            company_id=7, supplier_id=91, order_number="PO-SAGA-1",
            status=PurchaseOrder.Status.APPROVED, order_date=date(2026, 12, 4),
        )
        self.line = PurchaseOrderItem.objects.create(
            order=self.order, product_id=501, product_name="Widget",
            sku="W-501", quantity=Decimal("10.000"),
            unit_cost=Decimal("4.00"), subtotal=Decimal("40.00"),
        )

    @patch("purchases.sagas.inventory_stock_many", return_value={"operation_id": "op-1"})
    def test_goods_receipt_saga_posts_inventory_then_completes_receipt(self, inventory_call):
        receipt = GoodsReceipt.objects.create(
            company_id=7, order=self.order, warehouse_id=3,
            idempotency_key="receipt-1", request_hash="a" * 64,
            status=GoodsReceipt.Status.PENDING_INVENTORY, received_by=22,
        )
        GoodsReceiptItem.objects.create(
            receipt=receipt, purchase_order_item_id=self.line.pk,
            product_id=501, product_name="Widget", quantity=Decimal("3.000"),
        )
        key = "goods-receipt-7-" + "b" * 64
        create_purchase_saga(
            saga_type="purchases.goods_receipt", aggregate_type="GoodsReceipt",
            aggregate_id=receipt.pk, company_id=7, idempotency_key=key,
            payload={"receipt_id": receipt.pk, "company_id": 7, "user_id": 22,
                     "inventory_key": "inv-receipt-1", "order_number": self.order.order_number,
                     "request_hash": "a" * 64},
        )

        saga = execute_purchase_saga(key)

        receipt.refresh_from_db()
        self.line.refresh_from_db()
        self.order.refresh_from_db()
        self.assertEqual(saga.status, SagaExecution.Status.COMPLETED)
        self.assertEqual(receipt.status, GoodsReceipt.Status.COMPLETED)
        self.assertEqual(self.line.received_quantity, Decimal("3.000"))
        self.assertEqual(self.order.status, PurchaseOrder.Status.PARTIALLY_RECEIVED)
        inventory_call.assert_called_once()
        self.assertTrue(OutboxEvent.objects.filter(event_type="purchases.goods_receipt.completed").exists())

    @patch("purchases.sagas.inventory_stock_many", return_value={"operation_id": "op-2"})
    def test_supplier_return_saga_posts_stock_out_and_completes(self, inventory_call):
        supplier_return = SupplierReturn.objects.create(
            company_id=7, order=self.order, warehouse_id=3,
            return_number="SR-1", reason="Damaged",
            idempotency_key="return-1", request_hash="c" * 64,
            status=SupplierReturn.Status.PENDING_INVENTORY,
            created_by=22, approved_by=22,
        )
        SupplierReturnItem.objects.create(
            supplier_return=supplier_return, goods_receipt_item_id=9001,
            product_id=501, product_name="Widget", quantity=Decimal("2.000"),
        )
        key = "supplier-return-7-" + "d" * 64
        create_purchase_saga(
            saga_type="purchases.supplier_return", aggregate_type="SupplierReturn",
            aggregate_id=supplier_return.pk, company_id=7, idempotency_key=key,
            payload={"return_id": supplier_return.pk, "company_id": 7, "user_id": 22,
                     "inventory_key": "inv-return-1", "return_number": "SR-1",
                     "reason": "Damaged", "request_hash": "c" * 64},
        )

        saga = execute_purchase_saga(key)

        supplier_return.refresh_from_db()
        self.assertEqual(saga.status, SagaExecution.Status.COMPLETED)
        self.assertEqual(supplier_return.status, SupplierReturn.Status.COMPLETED)
        self.assertEqual(inventory_call.call_args.kwargs["direction"], "OUT")
        self.assertTrue(OutboxEvent.objects.filter(event_type="purchases.supplier_return.completed").exists())

    @patch("purchases.sagas.inventory_stock_many", side_effect=RuntimeError("inventory offline"))
    def test_inventory_failure_is_durable_and_retryable(self, inventory_call):
        receipt = GoodsReceipt.objects.create(
            company_id=7, order=self.order, warehouse_id=3,
            idempotency_key="receipt-fail", request_hash="e" * 64,
            status=GoodsReceipt.Status.PENDING_INVENTORY, received_by=22,
        )
        GoodsReceiptItem.objects.create(
            receipt=receipt, purchase_order_item_id=self.line.pk,
            product_id=501, product_name="Widget", quantity=Decimal("1.000"),
        )
        key = "goods-receipt-7-" + "f" * 64
        create_purchase_saga(
            saga_type="purchases.goods_receipt", aggregate_type="GoodsReceipt",
            aggregate_id=receipt.pk, company_id=7, idempotency_key=key,
            payload={"receipt_id": receipt.pk, "company_id": 7, "user_id": 22,
                     "inventory_key": "inv-receipt-fail", "order_number": self.order.order_number,
                     "request_hash": "e" * 64},
        )

        saga = execute_purchase_saga(key)

        receipt.refresh_from_db()
        self.assertEqual(saga.status, SagaExecution.Status.RETRY)
        self.assertEqual(receipt.status, GoodsReceipt.Status.PENDING_INVENTORY)
        self.assertIn("inventory offline", saga.last_error)
        inventory_call.assert_called_once()


    @patch("purchases.sagas.inventory_stock_many")
    def test_retry_backoff_is_enforced_even_when_saga_is_called_directly(self, inventory_call):
        receipt = GoodsReceipt.objects.create(
            company_id=7, order=self.order, warehouse_id=3,
            idempotency_key="receipt-backoff", request_hash="1" * 64,
            status=GoodsReceipt.Status.PENDING_INVENTORY, received_by=22,
        )
        GoodsReceiptItem.objects.create(
            receipt=receipt, purchase_order_item_id=self.line.pk,
            product_id=501, product_name="Widget", quantity=Decimal("1.000"),
        )
        key = "goods-receipt-7-" + "2" * 64
        saga = create_purchase_saga(
            saga_type="purchases.goods_receipt", aggregate_type="GoodsReceipt",
            aggregate_id=receipt.pk, company_id=7, idempotency_key=key,
            payload={"receipt_id": receipt.pk, "company_id": 7, "user_id": 22,
                     "inventory_key": "inv-receipt-backoff",
                     "request_hash": "1" * 64},
        )
        saga.next_attempt_at = timezone.now() + timedelta(hours=1)
        saga.save(update_fields=["next_attempt_at"])

        result = execute_purchase_saga(key)

        self.assertEqual(result.status, SagaExecution.Status.PENDING)
        self.assertEqual(result.attempts, 0)
        inventory_call.assert_not_called()

    def test_retry_after_inventory_success_reuses_same_idempotency_key(self):
        receipt = GoodsReceipt.objects.create(
            company_id=7, order=self.order, warehouse_id=3,
            idempotency_key="receipt-finalize-retry", request_hash="3" * 64,
            status=GoodsReceipt.Status.PENDING_INVENTORY, received_by=22,
        )
        GoodsReceiptItem.objects.create(
            receipt=receipt, purchase_order_item_id=self.line.pk,
            product_id=501, product_name="Widget", quantity=Decimal("2.000"),
        )
        key = "goods-receipt-7-" + "4" * 64
        create_purchase_saga(
            saga_type="purchases.goods_receipt", aggregate_type="GoodsReceipt",
            aggregate_id=receipt.pk, company_id=7, idempotency_key=key,
            payload={"receipt_id": receipt.pk, "company_id": 7, "user_id": 22,
                     "inventory_key": "stable-inventory-idempotency-key",
                     "request_hash": "3" * 64},
        )

        with patch("purchases.sagas.inventory_stock_many", return_value={"operation_id": "op-stable"}) as first_call:
            with patch("purchases.sagas._complete_saga", side_effect=RuntimeError("local finalization failed")):
                failed = execute_purchase_saga(key)

        receipt.refresh_from_db()
        self.assertEqual(failed.status, SagaExecution.Status.RETRY)
        self.assertEqual(receipt.status, GoodsReceipt.Status.PENDING_INVENTORY)
        first_call.assert_called_once()
        self.assertEqual(
            first_call.call_args.kwargs["idempotency_key"],
            "stable-inventory-idempotency-key",
        )

        failed.next_attempt_at = None
        failed.save(update_fields=["next_attempt_at"])
        with patch("purchases.sagas.inventory_stock_many", return_value={"operation_id": "op-stable"}) as retry_call:
            completed = execute_purchase_saga(key)

        receipt.refresh_from_db()
        self.assertEqual(completed.status, SagaExecution.Status.COMPLETED)
        self.assertEqual(receipt.status, GoodsReceipt.Status.COMPLETED)
        retry_call.assert_called_once()
        self.assertEqual(
            retry_call.call_args.kwargs["idempotency_key"],
            "stable-inventory-idempotency-key",
        )


class SupplierInvoiceDraftApiTests(TestCase):
    def setUp(self):
        self.factory = APIRequestFactory()
        self.user = type("Principal", (), {
            "id": 22, "company_id": 7, "is_authenticated": True,
            "permissions": frozenset({"MANAGE_PURCHASES", "VIEW_PURCHASES"}),
        })()
        self.document_snapshot_patcher = patch(
            "purchases.serializers.document_snapshot",
            return_value={
                "id": "12345678-1234-5678-1234-567812345678",
                "company_id": 7,
                "document_type": "SUPPLIER_INVOICE",
                "status": "VERIFIED",
            },
        )
        self.document_snapshot_patcher.start()
        self.addCleanup(self.document_snapshot_patcher.stop)
        self.payload = {
            "supplier_id": 91,
            "source_document_id": "12345678-1234-5678-1234-567812345678",
            "invoice_number": "FAC-2026-001",
            "invoice_date": "2026-12-05",
            "currency": "MAD",
            "total": "1234.50",
            "notes": "Human-reviewed source document",
        }

    @patch("purchases.serializers.crm_supplier", return_value={"id": 91, "company_id": 7, "is_active": True})
    def test_order_reference_and_ocr_lines_prepare_the_three_way_match(self, supplier_lookup):
        order = PurchaseOrder.objects.create(
            company_id=7, supplier_id=91, order_number="BC-2026-0021",
            status=PurchaseOrder.Status.RECEIVED, order_date=date(2026, 12, 1),
        )
        item = PurchaseOrderItem.objects.create(
            order=order, product_id=501, product_name="Ecran", sku="ZT-MON-024",
            quantity=Decimal("2.000"), unit_cost=Decimal("100.00"), tax_rate=Decimal("20.00"),
            subtotal=Decimal("200.00"),
        )
        payload = {
            **self.payload, "total": "240.00", "order_reference": "bc-2026-0021",
            "lines": [
                {"sku": "ZT-MON-024", "description": "Ecran 24", "quantity": "2", "unit_price": "100.00"},
                {"sku": "UNKNOWN-1", "quantity": "1", "unit_price": "5.00"},
            ],
        }
        request = self.factory.post("/api/purchases/supplier-invoice-drafts/from-document/", payload, format="json")
        force_authenticate(request, user=self.user)
        response = SupplierInvoiceDraftCreateAPIView.as_view()(request)
        self.assertEqual(response.status_code, 201)
        self.assertEqual((response.data["lines_created"], response.data["lines_matched_to_order"]), (2, 1))
        draft = SupplierInvoiceDraft.objects.get()
        self.assertEqual(draft.purchase_order_id, order.pk)
        first, second = draft.lines.order_by("line_number")
        self.assertEqual((first.purchase_order_item_id, first.product_id), (item.pk, 501))
        self.assertEqual((first.tax_rate, first.line_total), (Decimal("20.00"), Decimal("240.00")))
        self.assertIsNone(second.purchase_order_item_id)
        self.assertEqual(second.tax_rate, Decimal("0.00"))

    @patch("purchases.serializers.crm_supplier", return_value={"id": 91, "company_id": 7, "is_active": True})
    def test_order_reference_of_another_company_is_not_linked(self, supplier_lookup):
        PurchaseOrder.objects.create(
            company_id=8, supplier_id=91, order_number="BC-2026-0099",
            status=PurchaseOrder.Status.APPROVED, order_date=date(2026, 12, 1),
        )
        request = self.factory.post(
            "/api/purchases/supplier-invoice-drafts/from-document/",
            {**self.payload, "order_reference": "BC-2026-0099"}, format="json",
        )
        force_authenticate(request, user=self.user)
        self.assertEqual(SupplierInvoiceDraftCreateAPIView.as_view()(request).status_code, 201)
        self.assertIsNone(SupplierInvoiceDraft.objects.get().purchase_order_id)

    @patch("purchases.serializers.crm_supplier", return_value={"id": 91, "company_id": 7, "is_active": True})
    def test_creates_company_scoped_draft_without_posting_stock(self, supplier_lookup):
        request = self.factory.post("/api/purchases/supplier-invoice-drafts/from-document/", self.payload, format="json")
        force_authenticate(request, user=self.user)
        response = SupplierInvoiceDraftCreateAPIView.as_view()(request)
        self.assertEqual(response.status_code, 201)
        draft = SupplierInvoiceDraft.objects.get()
        self.assertEqual(draft.company_id, 7)
        self.assertEqual(draft.created_by, 22)
        self.assertEqual(draft.status, SupplierInvoiceDraft.Status.DRAFT)
        self.assertEqual(draft.total, Decimal("1234.50"))
        self.assertEqual(str(draft.source_document_id), self.payload["source_document_id"])
        supplier_lookup.assert_called_once_with(91, 7, None)

    @patch("purchases.serializers.crm_supplier", return_value={"id": 91, "company_id": 7, "is_active": True})
    def test_duplicate_supplier_invoice_number_returns_conflict(self, supplier_lookup):
        for _ in range(2):
            request = self.factory.post("/api/purchases/supplier-invoice-drafts/from-document/", self.payload, format="json")
            force_authenticate(request, user=self.user)
            response = SupplierInvoiceDraftCreateAPIView.as_view()(request)
        self.assertEqual(response.status_code, 409)
        self.assertEqual(SupplierInvoiceDraft.objects.count(), 1)

    @patch("purchases.serializers.crm_supplier", return_value={"id": 91, "company_id": 7, "is_active": True})
    def test_nonpositive_invoice_total_is_rejected(self, supplier_lookup):
        payload = {**self.payload, "total": "0"}
        request = self.factory.post("/api/purchases/supplier-invoice-drafts/from-document/", payload, format="json")
        force_authenticate(request, user=self.user)
        response = SupplierInvoiceDraftCreateAPIView.as_view()(request)
        self.assertEqual(response.status_code, 400)
        self.assertEqual(SupplierInvoiceDraft.objects.count(), 0)

    def test_requires_manage_purchases_permission(self):
        user = type("Principal", (), {
            "id": 23, "company_id": 7, "is_authenticated": True,
            "permissions": frozenset({"VIEW_PURCHASES"}),
        })()
        request = self.factory.post("/api/purchases/supplier-invoice-drafts/from-document/", self.payload, format="json")
        force_authenticate(request, user=user)
        response = SupplierInvoiceDraftCreateAPIView.as_view()(request)
        self.assertEqual(response.status_code, 403)


    def test_list_is_limited_to_authenticated_company(self):
        SupplierInvoiceDraft.objects.create(
            company_id=7, supplier_id=91,
            source_document_id="12345678-1234-5678-1234-567812345678",
            invoice_number="LOCAL-1", invoice_date=date(2026, 12, 5),
            currency="MAD", total=Decimal("10.00"), created_by=22,
        )
        SupplierInvoiceDraft.objects.create(
            company_id=8, supplier_id=92,
            source_document_id="22345678-1234-5678-1234-567812345678",
            invoice_number="OTHER-1", invoice_date=date(2026, 12, 5),
            currency="MAD", total=Decimal("20.00"), created_by=33,
        )
        request = self.factory.get("/api/purchases/supplier-invoice-drafts/")
        force_authenticate(request, user=self.user)
        response = SupplierInvoiceDraftCreateAPIView.as_view()(request)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(response.data[0]["invoice_number"], "LOCAL-1")


class SupplierInvoiceDraftPurchaseOrderLinkTests(TestCase):
    def setUp(self):
        self.factory = APIRequestFactory()
        self.user = type("Principal", (), {
            "id": 22, "company_id": 7, "is_authenticated": True,
            "permissions": frozenset({"MANAGE_PURCHASES", "VIEW_PURCHASES"}),
        })()
        self.order = PurchaseOrder.objects.create(
            company_id=7, supplier_id=91, order_number="PO-INVOICE-LINK",
            status=PurchaseOrder.Status.APPROVED, order_date=date(2026, 12, 5),
        )
        self.draft = SupplierInvoiceDraft.objects.create(
            company_id=7, supplier_id=91,
            source_document_id="32345678-1234-5678-1234-567812345678",
            invoice_number="FAC-LINK-1", invoice_date=date(2026, 12, 5),
            currency="MAD", total=Decimal("100.00"), created_by=22,
        )

    def test_links_approved_order_for_same_company_and_supplier(self):
        request = self.factory.post(
            f"/api/purchases/supplier-invoice-drafts/{self.draft.pk}/link-order/",
            {"purchase_order_id": self.order.pk}, format="json",
        )
        force_authenticate(request, user=self.user)
        response = SupplierInvoiceDraftLinkOrderAPIView.as_view()(request, draft_id=self.draft.pk)
        self.assertEqual(response.status_code, 200)
        self.draft.refresh_from_db()
        self.assertEqual(self.draft.purchase_order_id, self.order.pk)

    def test_rejects_order_from_another_company(self):
        foreign_order = PurchaseOrder.objects.create(
            company_id=8, supplier_id=91, order_number="PO-FOREIGN-LINK",
            status=PurchaseOrder.Status.APPROVED, order_date=date(2026, 12, 5),
        )
        request = self.factory.post(
            f"/api/purchases/supplier-invoice-drafts/{self.draft.pk}/link-order/",
            {"purchase_order_id": foreign_order.pk}, format="json",
        )
        force_authenticate(request, user=self.user)
        response = SupplierInvoiceDraftLinkOrderAPIView.as_view()(request, draft_id=self.draft.pk)
        self.assertEqual(response.status_code, 400)
        self.draft.refresh_from_db()
        self.assertIsNone(self.draft.purchase_order_id)

    def test_rejects_order_for_different_supplier(self):
        other_supplier_order = PurchaseOrder.objects.create(
            company_id=7, supplier_id=92, order_number="PO-WRONG-SUPPLIER",
            status=PurchaseOrder.Status.APPROVED, order_date=date(2026, 12, 5),
        )
        request = self.factory.post(
            f"/api/purchases/supplier-invoice-drafts/{self.draft.pk}/link-order/",
            {"purchase_order_id": other_supplier_order.pk}, format="json",
        )
        force_authenticate(request, user=self.user)
        response = SupplierInvoiceDraftLinkOrderAPIView.as_view()(request, draft_id=self.draft.pk)
        self.assertEqual(response.status_code, 400)
        self.draft.refresh_from_db()
        self.assertIsNone(self.draft.purchase_order_id)


class SupplierInvoiceThreeWayMatchSafetyTests(TestCase):
    def setUp(self):
        self.factory = APIRequestFactory()
        self.user = type("Principal", (), {
            "id": 22, "company_id": 7, "is_authenticated": True,
            "permissions": frozenset({"MANAGE_PURCHASES", "VIEW_PURCHASES"}),
        })()
        self.order = PurchaseOrder.objects.create(
            company_id=7, supplier_id=91, order_number="PO-MATCH-SAFETY",
            status=PurchaseOrder.Status.PARTIALLY_RECEIVED, order_date=date(2026, 12, 5),
        )
        self.po_line = PurchaseOrderItem.objects.create(
            order=self.order, product_id=501, product_name="Widget",
            quantity=Decimal("10.000"), received_quantity=Decimal("5.000"),
            unit_cost=Decimal("4.00"), tax_rate=Decimal("20.00"),
            tax_amount=Decimal("8.00"), subtotal=Decimal("40.00"),
        )
        self.receipt = GoodsReceipt.objects.create(
            company_id=7, order=self.order, warehouse_id=3,
            idempotency_key="match-receipt-1", request_hash="b" * 64,
            status=GoodsReceipt.Status.COMPLETED, received_by=22,
        )
        GoodsReceiptItem.objects.create(
            receipt=self.receipt, purchase_order_item_id=self.po_line.pk,
            product_id=501, product_name="Widget", quantity=Decimal("5.000"),
        )
        self.draft = SupplierInvoiceDraft.objects.create(
            company_id=7, supplier_id=91,
            source_document_id="42345678-1234-5678-1234-567812345678",
            purchase_order=self.order, invoice_number="FAC-MATCH-1",
            invoice_date=date(2026, 12, 5), currency="MAD",
            total=Decimal("28.80"), created_by=22,
        )

    def _match(self):
        request = self.factory.get(
            f"/api/purchases/supplier-invoice-drafts/{self.draft.pk}/match/"
        )
        force_authenticate(request, user=self.user)
        return SupplierInvoiceDraftMatchAPIView.as_view()(request, draft_id=self.draft.pk)

    def test_cumulative_split_invoice_quantity_cannot_exceed_received_quantity(self):
        for line_number in (1, 2):
            SupplierInvoiceDraftLine.objects.create(
                draft=self.draft, line_number=line_number, description="Widget",
                product_id=501, purchase_order_item_id=self.po_line.pk,
                quantity=Decimal("3.000"), unit_price=Decimal("4.00"),
                tax_rate=Decimal("20.00"), tax_amount=Decimal("2.40"),
                line_total=Decimal("14.40"),
            )

        response = self._match()

        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.data["approval_allowed"])
        self.assertEqual(response.data["status"], "VARIANCE")
        self.assertEqual(
            response.data["lines"][0]["total_invoiced_quantity_for_po_line"],
            "6.000",
        )
        self.assertFalse(response.data["lines"][0]["quantity_match"])

    def test_product_only_match_is_rejected_when_product_has_multiple_po_lines(self):
        PurchaseOrderItem.objects.create(
            order=self.order, product_id=501, product_name="Widget alternate line",
            quantity=Decimal("2.000"), unit_cost=Decimal("4.00"),
            tax_rate=Decimal("20.00"), tax_amount=Decimal("0.00"),
            subtotal=Decimal("8.00"),
        )
        SupplierInvoiceDraftLine.objects.create(
            draft=self.draft, line_number=1, description="Widget",
            product_id=501, quantity=Decimal("1.000"),
            unit_price=Decimal("4.00"), tax_rate=Decimal("20.00"),
            tax_amount=Decimal("0.80"), line_total=Decimal("4.80"),
        )
        self.draft.total = Decimal("4.80")
        self.draft.save(update_fields=["total"])

        response = self._match()

        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.data["approval_allowed"])
        self.assertEqual(response.data["lines"][0]["status"], "UNMATCHED")
