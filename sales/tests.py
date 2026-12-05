
from decimal import Decimal
from types import SimpleNamespace
from threading import Barrier
from concurrent.futures import ThreadPoolExecutor

from django.test import TestCase, TransactionTestCase, SimpleTestCase
from django.db import close_old_connections
from rest_framework.exceptions import ValidationError
from rest_framework.test import APITestCase, APIRequestFactory, force_authenticate
from rest_framework import status

from .models import SalesOrder, SalesOrderItem, SalesInvoice, InvoicePayment
from auditlog.models import AuditEvent
from catalog.models import Category, Product
from crm.models import Customer
from inventory.models import StockMovement, StockOperation, StockBalance, Warehouse
from inventory.services import stock_out_many
from .serializers import SalesOrderSerializer
from .services import (
    calculate_order_totals,
    validate_order_transition,
)
from .views import (
    SalesOrderListCreateAPIView,
    SalesOrderDetailAPIView,
    SalesOrderConfirmAPIView,
    SalesOrderCancelAPIView,
    SalesInvoiceVoidAPIView,
)


# ==========================================
# SALES ORDER SERIALIZER TESTS
# ==========================================

class SalesReferenceFixtureMixin:
    def create_reference_fixtures(self):
        self.customer = Customer.objects.using('crm').create(
            company_id=1,
            name='Sales Test Customer'
        )
        self.other_company_customer = Customer.objects.using('crm').create(
            company_id=2,
            name='Other Company Customer'
        )
        category = Category.objects.using('catalog').create(
            company_id=1,
            name='Sales Test Category'
        )
        self.product_1 = Product.objects.using('catalog').create(
            company_id=1,
            category=category,
            name='Sales Test Product 1',
            sku='SALES-TEST-1',
            purchase_price=Decimal('10.00'),
            selling_price=Decimal('100.00'),
            tax_rate=Decimal('0.00'),
        )
        self.product_2 = Product.objects.using('catalog').create(
            company_id=1,
            category=category,
            name='Sales Test Product 2',
            sku='SALES-TEST-2',
            purchase_price=Decimal('5.00'),
            selling_price=Decimal('50.00'),
            tax_rate=Decimal('0.00'),
        )


class SalesOrderSerializerTests(SalesReferenceFixtureMixin, TestCase):

    databases = {'sales', 'catalog', 'crm'}

    def setUp(self):
        self.create_reference_fixtures()

    def get_valid_data(self):
        return {
            'customer_id': self.customer.id,
            'order_number': 'SO-TEST-001',
            'discount': '10.00',
            'items': [
                {
                    'product_id': self.product_1.id,
                    'quantity': '2.000',
                    'unit_price': '100.00'
                },
                {
                    'product_id': self.product_2.id,
                    'quantity': '3.000',
                    'unit_price': '50.00'
                },
            ],
        }

    def test_create_order_with_items(self):

        serializer = SalesOrderSerializer(
            data=self.get_valid_data(),
            context={'company_id': 1}
        )

        self.assertTrue(serializer.is_valid(), serializer.errors)

        order = serializer.save(
            company_id=1,
            created_by=1
        )

        self.assertEqual(order.subtotal, Decimal('350.00'))
        self.assertEqual(order.discount, Decimal('10.00'))
        self.assertEqual(order.total, Decimal('340.00'))
        self.assertEqual(order.items.count(), 2)

    def test_customer_from_another_company_is_rejected(self):
        data = self.get_valid_data()
        data['customer_id'] = self.other_company_customer.id

        serializer = SalesOrderSerializer(
            data=data,
            context={'company_id': 1}
        )

        self.assertFalse(serializer.is_valid())
        self.assertIn('customer_id', serializer.errors)

    def test_product_from_another_company_is_rejected(self):
        other_category = Category.objects.using('catalog').create(
            company_id=2,
            name='Other Company Category'
        )
        other_product = Product.objects.using('catalog').create(
            company_id=2,
            category=other_category,
            name='Other Company Product',
            sku='OTHER-COMPANY-1',
            purchase_price=Decimal('1.00'),
            selling_price=Decimal('2.00')
        )
        data = self.get_valid_data()
        data['items'][0]['product_id'] = other_product.id

        serializer = SalesOrderSerializer(
            data=data,
            context={'company_id': 1}
        )

        self.assertFalse(serializer.is_valid())
        self.assertIn('items', serializer.errors)

    def test_nonexistent_product_is_rejected(self):
        data = self.get_valid_data()
        data["items"][0]["product_id"] = 987654321

        serializer = SalesOrderSerializer(
            data=data,
            context={"company_id": 1}
        )

        self.assertFalse(serializer.is_valid())
        self.assertIn("items", serializer.errors)

    def test_patch_items_replaces_lines_and_recalculates_totals(self):
        order = SalesOrder.objects.using('sales').create(
            company_id=1,
            customer_id=self.customer.id,
            order_number='SO-UPDATE-001',
            subtotal=Decimal('100.00'),
            discount=Decimal('0.00'),
            total=Decimal('100.00'),
            created_by=1
        )
        from .models import SalesOrderItem
        SalesOrderItem.objects.using('sales').create(
            order=order,
            product_id=self.product_1.id,
            quantity=Decimal('1.000'),
            unit_price=Decimal('100.00'),
            subtotal=Decimal('100.00')
        )

        serializer = SalesOrderSerializer(
            order,
            data={
                'items': [{
                    'product_id': self.product_2.id,
                    'quantity': '2.000',
                    'unit_price': '50.00'
                }]
            },
            partial=True,
            context={'company_id': 1}
        )
        self.assertTrue(serializer.is_valid(), serializer.errors)
        updated = serializer.save()

        self.assertEqual(updated.subtotal, Decimal('100.00'))
        self.assertEqual(updated.total, Decimal('100.00'))
        self.assertEqual(updated.items.count(), 1)
        self.assertEqual(updated.items.first().product_id, self.product_2.id)

    def test_stale_draft_instance_cannot_update_order_after_confirmation_started(self):
        order = SalesOrder.objects.using('sales').create(
            company_id=1,
            customer_id=self.customer.id,
            order_number='SO-STALE-UPDATE-001',
            status=SalesOrder.Status.DRAFT,
            subtotal=Decimal('100.00'),
            discount=Decimal('0.00'),
            total=Decimal('100.00'),
            notes='Original notes',
            created_by=1,
        )
        stale_instance = SalesOrder.objects.using('sales').get(pk=order.pk)

        # Simulate confirmation winning the race after the API loaded the
        # draft instance but before the serializer performs its update.
        SalesOrder.objects.using('sales').filter(pk=order.pk).update(
            status=SalesOrder.Status.CONFIRMATION_PENDING
        )

        serializer = SalesOrderSerializer(
            stale_instance,
            data={'notes': 'Must not overwrite pending order'},
            partial=True,
            context={'company_id': 1},
        )
        self.assertTrue(serializer.is_valid(), serializer.errors)

        with self.assertRaises(ValidationError):
            serializer.save()

        current = SalesOrder.objects.using('sales').get(pk=order.pk)
        self.assertEqual(current.status, SalesOrder.Status.CONFIRMATION_PENDING)
        self.assertEqual(current.notes, 'Original notes')

    def test_patch_discount_recalculates_totals_using_existing_items(self):
        order = SalesOrder.objects.using('sales').create(
            company_id=1,
            customer_id=self.customer.id,
            order_number='SO-UPDATE-002',
            subtotal=Decimal('100.00'),
            discount=Decimal('0.00'),
            total=Decimal('100.00'),
            created_by=1
        )
        from .models import SalesOrderItem
        SalesOrderItem.objects.using('sales').create(
            order=order,
            product_id=self.product_1.id,
            quantity=Decimal('1.000'),
            unit_price=Decimal('100.00'),
            subtotal=Decimal('100.00')
        )

        serializer = SalesOrderSerializer(
            order,
            data={'discount': '15.00'},
            partial=True,
            context={'company_id': 1}
        )
        self.assertTrue(serializer.is_valid(), serializer.errors)
        updated = serializer.save()

        self.assertEqual(updated.subtotal, Decimal('100.00'))
        self.assertEqual(updated.discount, Decimal('15.00'))
        self.assertEqual(updated.total, Decimal('85.00'))
        self.assertEqual(updated.items.count(), 1)

    def test_line_totals_are_rounded_to_currency_precision(self):
        items = [{
            'quantity': Decimal('1.000'),
            'unit_price': Decimal('0.335')
        }]
        result = calculate_order_totals(items)
        self.assertEqual(result['subtotal'], Decimal('0.34'))
        self.assertEqual(result['total'], Decimal('0.34'))

    def test_calculate_order_totals_applies_vat_per_line(self):
        items = [
            {
                'quantity': Decimal('2.000'),
                'unit_price': Decimal('100.00'),
                'tax_rate': Decimal('20.00'),
            },
            {
                'quantity': Decimal('1.000'),
                'unit_price': Decimal('50.00'),
                'tax_rate': Decimal('10.00'),
            },
            {
                'quantity': Decimal('1.000'),
                'unit_price': Decimal('25.00'),
                'tax_rate': Decimal('0.00'),
            },
        ]
        result = calculate_order_totals(items)
        self.assertEqual(result['subtotal'], Decimal('275.00'))
        self.assertEqual(result['tax_total'], Decimal('45.50'))
        self.assertEqual(result['total'], Decimal('320.50'))
        self.assertEqual(
            [line['tax_amount'] for line in result['line_tax']],
            [Decimal('40.00'), Decimal('5.00'), Decimal('0.00')],
        )

    def test_discount_is_allocated_before_vat_calculation(self):
        items = [
            {
                'quantity': Decimal('1.000'),
                'unit_price': Decimal('100.00'),
                'tax_rate': Decimal('20.00'),
            },
            {
                'quantity': Decimal('1.000'),
                'unit_price': Decimal('100.00'),
                'tax_rate': Decimal('10.00'),
            },
        ]
        result = calculate_order_totals(items, Decimal('20.00'))
        self.assertEqual(result['subtotal'], Decimal('200.00'))
        self.assertEqual(result['tax_total'], Decimal('27.00'))
        self.assertEqual(result['total'], Decimal('207.00'))

    def test_discount_cannot_exceed_subtotal(self):

        data = self.get_valid_data()
        data['discount'] = '400.00'

        serializer = SalesOrderSerializer(data=data, context={'company_id': 1})

        self.assertTrue(serializer.is_valid(), serializer.errors)

        with self.assertRaises(ValidationError):
            serializer.save(company_id=1, created_by=1)

        self.assertEqual(
            SalesOrder.objects.using('sales').count(),
            0
        )

    def test_create_order_requires_at_least_one_item(self):
        data = self.get_valid_data()
        data.pop("items")

        serializer = SalesOrderSerializer(
            data=data,
            context={"company_id": 1},
        )

        self.assertFalse(serializer.is_valid())
        self.assertIn("items", serializer.errors)

    def test_quantity_must_be_positive(self):

        data = self.get_valid_data()
        data['items'][0]['quantity'] = '0'

        serializer = SalesOrderSerializer(data=data, context={'company_id': 1})

        self.assertFalse(serializer.is_valid())


# ==========================================
# SALES BUSINESS LOGIC TESTS
# ==========================================

class SalesServiceTests(SimpleTestCase):

    def test_calculate_order_totals(self):

        items = [
            {
                'quantity': Decimal('2.000'),
                'unit_price': Decimal('100.00')
            },
            {
                'quantity': Decimal('3.000'),
                'unit_price': Decimal('50.00')
            },
        ]

        result = calculate_order_totals(
            items,
            Decimal('10.00')
        )

        self.assertEqual(result['subtotal'], Decimal('350.00'))
        self.assertEqual(result['discount'], Decimal('10.00'))
        self.assertEqual(result['total'], Decimal('340.00'))

    def test_discount_cannot_exceed_subtotal(self):

        items = [
            {
                'quantity': Decimal('2.000'),
                'unit_price': Decimal('100.00')
            }
        ]

        with self.assertRaises(ValueError):
            calculate_order_totals(
                items,
                Decimal('300.00')
            )


# ==========================================
# ORDER STATUS TRANSITION TESTS
# ==========================================

class SalesOrderTransitionTests(SimpleTestCase):

    def test_draft_to_confirmed_is_allowed(self):

        result = validate_order_transition(
            'DRAFT',
            'CONFIRMATION_PENDING'
        )

        self.assertTrue(result)

    def test_draft_to_cancelled_is_allowed(self):

        result = validate_order_transition(
            'DRAFT',
            'CANCELLED'
        )

        self.assertTrue(result)

    def test_confirmed_to_cancelled_is_allowed(self):

        result = validate_order_transition(
            'CONFIRMED',
            'CANCELLATION_PENDING'
        )

        self.assertTrue(result)

    def test_cancelled_to_confirmed_is_rejected(self):

        with self.assertRaises(ValueError):
            validate_order_transition(
                'CANCELLED',
                'CONFIRMED'
            )

    def test_confirmed_to_confirmed_is_rejected(self):

        with self.assertRaises(ValueError):
            validate_order_transition(
                'CONFIRMED',
                'CONFIRMED'
            )

    def test_cancelled_to_cancelled_is_rejected(self):

        with self.assertRaises(ValueError):
            validate_order_transition(
                'CANCELLED',
                'CANCELLED'
            )


# ==========================================
# SALES API VIEW TESTS
# ==========================================

class SalesOrderAPIViewTests(SalesReferenceFixtureMixin, TestCase):

    databases = {'sales', 'catalog', 'crm', 'inventory'}

    def setUp(self):

        self.create_reference_fixtures()
        from unittest.mock import patch
        patcher = patch(
            "accounts.permissions.HasRolePermission.has_permission",
            return_value=True,
        )
        patcher.start()
        self.addCleanup(patcher.stop)
        self.factory = APIRequestFactory()

        self.user = SimpleNamespace(
            id=1,
            pk=1,
            company_id=1,
            is_authenticated=True
        )

        self.order = SalesOrder.objects.using('sales').create(
            company_id=1,
            customer_id=self.customer.id,
            order_number='SO-API-001',
            status=SalesOrder.Status.DRAFT,
            subtotal=Decimal('100.00'),
            discount=Decimal('0.00'),
            total=Decimal('100.00'),
            created_by=1
        )

        from inventory.models import Warehouse, StockBalance
        self.warehouse = Warehouse.objects.using('inventory').create(
            company_id=1, name='Sales Integration Warehouse',
            is_default=True, is_active=True,
        )
        self.balance_1 = StockBalance.objects.using('inventory').create(
            company_id=1, warehouse=self.warehouse,
            product_id=self.product_1.id, quantity=Decimal('20.000'),
            minimum_stock=Decimal('0.000'),
        )
        self.balance_2 = StockBalance.objects.using('inventory').create(
            company_id=1, warehouse=self.warehouse,
            product_id=self.product_2.id, quantity=Decimal('20.000'),
            minimum_stock=Decimal('0.000'),
        )
        SalesOrderItem.objects.using('sales').create(
            order=self.order, product_id=self.product_1.id,
            quantity=Decimal('2.000'), unit_price=Decimal('100.00'),
            subtotal=Decimal('200.00'),
        )

    def test_list_orders(self):

        request = self.factory.get('/api/sales/orders/')

        force_authenticate(request, user=self.user)

        response = SalesOrderListCreateAPIView.as_view()(request)

        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_create_order(self):

        data = {
            'customer_id': self.customer.id,
            'order_number': 'SO-API-002',
            'discount': '10.00',
            'items': [
                {
                    'product_id': self.product_1.id,
                    'quantity': '2.000',
                    'unit_price': '100.00'
                }
            ]
        }

        request = self.factory.post(
            '/api/sales/orders/',
            data,
            format='json'
        )

        force_authenticate(request, user=self.user)

        response = SalesOrderListCreateAPIView.as_view()(request)

        self.assertEqual(
            response.status_code,
            status.HTTP_201_CREATED
        )

        self.assertEqual(response.data['company_id'], 1)
        self.assertEqual(response.data['subtotal'], '200.00')
        self.assertEqual(response.data['total'], '190.00')

    def test_user_cannot_access_another_company_order(self):

        other_order = SalesOrder.objects.using('sales').create(
            company_id=2,
            customer_id=20,
            order_number='SO-OTHER-001',
            subtotal=Decimal('100.00'),
            discount=Decimal('0.00'),
            total=Decimal('100.00'),
            created_by=2
        )

        request = self.factory.get(
            f'/api/sales/orders/{other_order.id}/'
        )

        force_authenticate(request, user=self.user)

        response = SalesOrderDetailAPIView.as_view()(
            request,
            pk=other_order.id
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_404_NOT_FOUND
        )

    def test_draft_order_can_be_updated(self):

        request = self.factory.patch(
            f'/api/sales/orders/{self.order.id}/',
            {'notes': 'Updated draft'},
            format='json'
        )

        force_authenticate(request, user=self.user)

        response = SalesOrderDetailAPIView.as_view()(
            request,
            pk=self.order.id
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK
        )

    def test_confirmed_order_cannot_be_updated(self):

        self.order.status = SalesOrder.Status.CONFIRMED
        self.order.save(using='sales')

        request = self.factory.patch(
            f'/api/sales/orders/{self.order.id}/',
            {'notes': 'Trying to update'},
            format='json'
        )

        force_authenticate(request, user=self.user)

        response = SalesOrderDetailAPIView.as_view()(
            request,
            pk=self.order.id
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST
        )


    def test_draft_order_can_be_confirmed(self):
        request = self.factory.post(
            f'/api/sales/orders/{self.order.id}/confirm/'
        )
        force_authenticate(request, user=self.user)

        response = SalesOrderConfirmAPIView.as_view()(
            request, pk=self.order.id
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['status'], SalesOrder.Status.CONFIRMED)
        self.balance_1.refresh_from_db(using='inventory')
        self.assertEqual(self.balance_1.quantity, Decimal('18.000'))

    def test_confirmed_order_cannot_be_confirmed_twice(self):
        self.order.status = SalesOrder.Status.CONFIRMED
        self.order.save(using='sales')

        request = self.factory.post(
            f'/api/sales/orders/{self.order.id}/confirm/'
        )
        force_authenticate(request, user=self.user)

        response = SalesOrderConfirmAPIView.as_view()(
            request, pk=self.order.id
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(
            SalesOrder.objects.using('sales').get(pk=self.order.id).status,
            SalesOrder.Status.CONFIRMED
        )

    def test_draft_order_can_be_cancelled(self):
        request = self.factory.post(
            f'/api/sales/orders/{self.order.id}/cancel/'
        )
        force_authenticate(request, user=self.user)

        response = SalesOrderCancelAPIView.as_view()(
            request, pk=self.order.id
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['status'], SalesOrder.Status.CANCELLED)

    def test_confirmed_order_can_be_cancelled(self):
        confirm_request = self.factory.post(
            f'/api/sales/orders/{self.order.id}/confirm/'
        )
        force_authenticate(confirm_request, user=self.user)
        confirm_response = SalesOrderConfirmAPIView.as_view()(
            confirm_request, pk=self.order.id
        )
        self.assertEqual(confirm_response.status_code, status.HTTP_200_OK)

        request = self.factory.post(
            f'/api/sales/orders/{self.order.id}/cancel/'
        )
        force_authenticate(request, user=self.user)

        response = SalesOrderCancelAPIView.as_view()(
            request, pk=self.order.id
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['status'], SalesOrder.Status.CANCELLED)
        self.balance_1.refresh_from_db(using='inventory')
        self.assertEqual(self.balance_1.quantity, Decimal('20.000'))

    def test_invoiced_order_cannot_be_cancelled(self):
        from django.utils import timezone

        confirm_request = self.factory.post(
            f'/api/sales/orders/{self.order.id}/confirm/'
        )
        force_authenticate(confirm_request, user=self.user)
        confirm_response = SalesOrderConfirmAPIView.as_view()(
            confirm_request, pk=self.order.id
        )
        self.assertEqual(confirm_response.status_code, status.HTTP_200_OK)

        SalesInvoice.objects.using("sales").create(
            company_id=1,
            order=self.order,
            customer_id=self.customer.id,
            invoice_number="INV-CANCEL-BLOCK-001",
            status=SalesInvoice.Status.ISSUED,
            currency="MAD",
            customer_name=self.customer.name,
            customer_email="",
            issue_date=timezone.localdate(),
            subtotal=Decimal("200.00"),
            discount=Decimal("0.00"),
            tax_total=Decimal("0.00"),
            total=Decimal("200.00"),
            amount_paid=Decimal("0.00"),
            notes="",
            issued_at=timezone.now(),
            created_by=1,
        )

        cancel_request = self.factory.post(
            f'/api/sales/orders/{self.order.id}/cancel/'
        )
        force_authenticate(cancel_request, user=self.user)
        cancel_response = SalesOrderCancelAPIView.as_view()(
            cancel_request, pk=self.order.id
        )

        self.assertEqual(cancel_response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("invoice", cancel_response.data)
        self.order.refresh_from_db(using="sales")
        self.assertEqual(self.order.status, SalesOrder.Status.CONFIRMED)
        self.balance_1.refresh_from_db(using="inventory")
        self.assertEqual(self.balance_1.quantity, Decimal("18.000"))

    def test_order_with_void_invoice_can_be_cancelled(self):
        from django.utils import timezone

        confirm_request = self.factory.post(
            f'/api/sales/orders/{self.order.id}/confirm/'
        )
        force_authenticate(confirm_request, user=self.user)
        confirm_response = SalesOrderConfirmAPIView.as_view()(
            confirm_request, pk=self.order.id
        )
        self.assertEqual(confirm_response.status_code, status.HTTP_200_OK)

        SalesInvoice.objects.using("sales").create(
            company_id=1,
            order=self.order,
            customer_id=self.customer.id,
            invoice_number="INV-VOID-CANCEL-001",
            status=SalesInvoice.Status.VOID,
            currency="MAD",
            customer_name=self.customer.name,
            customer_email="",
            issue_date=timezone.localdate(),
            subtotal=Decimal("200.00"),
            discount=Decimal("0.00"),
            tax_total=Decimal("0.00"),
            total=Decimal("200.00"),
            amount_paid=Decimal("0.00"),
            notes="",
            issued_at=timezone.now(),
            created_by=1,
        )

        cancel_request = self.factory.post(
            f'/api/sales/orders/{self.order.id}/cancel/'
        )
        force_authenticate(cancel_request, user=self.user)
        cancel_response = SalesOrderCancelAPIView.as_view()(
            cancel_request, pk=self.order.id
        )

        self.assertEqual(cancel_response.status_code, status.HTTP_200_OK)
        self.assertEqual(cancel_response.data["status"], SalesOrder.Status.CANCELLED)
        self.balance_1.refresh_from_db(using="inventory")
        self.assertEqual(self.balance_1.quantity, Decimal("20.000"))

    def test_confirmed_order_can_be_cancelled_after_product_deactivation(self):
        confirm_request = self.factory.post(
            f'/api/sales/orders/{self.order.id}/confirm/'
        )
        force_authenticate(confirm_request, user=self.user)
        confirm_response = SalesOrderConfirmAPIView.as_view()(
            confirm_request, pk=self.order.id
        )
        self.assertEqual(confirm_response.status_code, status.HTTP_200_OK)

        Product.objects.using("catalog").filter(
            pk=self.product_1.id
        ).update(is_active=False)

        cancel_request = self.factory.post(
            f'/api/sales/orders/{self.order.id}/cancel/'
        )
        force_authenticate(cancel_request, user=self.user)
        cancel_response = SalesOrderCancelAPIView.as_view()(
            cancel_request, pk=self.order.id
        )

        self.assertEqual(cancel_response.status_code, status.HTTP_200_OK)
        self.assertEqual(cancel_response.data["status"], SalesOrder.Status.CANCELLED)
        self.balance_1.refresh_from_db(using="inventory")
        self.assertEqual(self.balance_1.quantity, Decimal("20.000"))

    def test_confirmation_pending_order_can_be_cancelled_when_inventory_never_committed(self):
        from unittest.mock import patch
        from django.core.exceptions import ValidationError as DjangoValidationError

        with patch(
            "sales.views.stock_out_many",
            side_effect=DjangoValidationError("Insufficient stock"),
        ):
            confirm_request = self.factory.post(
                f'/api/sales/orders/{self.order.id}/confirm/'
            )
            force_authenticate(confirm_request, user=self.user)
            confirm_response = SalesOrderConfirmAPIView.as_view()(
                confirm_request, pk=self.order.id
            )

        self.assertEqual(confirm_response.status_code, status.HTTP_400_BAD_REQUEST)
        self.order.refresh_from_db(using="sales")
        self.assertEqual(self.order.status, SalesOrder.Status.CONFIRMATION_PENDING)
        self.assertFalse(
            StockOperation.objects.using("inventory").filter(
                company_id=1,
                idempotency_key=f"sales-order-{self.order.pk}-confirm-v1",
            ).exists()
        )

        cancel_request = self.factory.post(
            f'/api/sales/orders/{self.order.id}/cancel/'
        )
        force_authenticate(cancel_request, user=self.user)
        cancel_response = SalesOrderCancelAPIView.as_view()(
            cancel_request, pk=self.order.id
        )

        self.assertEqual(cancel_response.status_code, status.HTTP_200_OK)
        self.assertEqual(cancel_response.data["status"], SalesOrder.Status.CANCELLED)
        self.balance_1.refresh_from_db(using="inventory")
        self.assertEqual(self.balance_1.quantity, Decimal("20.000"))
        self.assertFalse(
            StockOperation.objects.using("inventory").filter(
                company_id=1,
                idempotency_key=f"sales-order-{self.order.pk}-cancel-v1",
            ).exists()
        )

    def test_confirmation_recovers_after_inventory_service_failure(self):
        from unittest.mock import patch
        from django.core.exceptions import ValidationError as DjangoValidationError

        from sales.views import stock_out_many as real_stock_out_many
        attempts = {"count": 0}

        def fail_once_then_run_stock_out(**kwargs):
            attempts["count"] += 1
            if attempts["count"] == 1:
                raise DjangoValidationError("Temporary inventory failure")
            return real_stock_out_many(**kwargs)

        with patch(
            "sales.views.stock_out_many",
            side_effect=fail_once_then_run_stock_out,
        ) as stock_out_mock:
            first_request = self.factory.post(
                f'/api/sales/orders/{self.order.id}/confirm/'
            )
            force_authenticate(first_request, user=self.user)
            first_response = SalesOrderConfirmAPIView.as_view()(
                first_request, pk=self.order.id
            )

            self.assertEqual(first_response.status_code, status.HTTP_400_BAD_REQUEST)
            self.order.refresh_from_db(using="sales")
            self.assertEqual(
                self.order.status, SalesOrder.Status.CONFIRMATION_PENDING
            )

            retry_request = self.factory.post(
                f'/api/sales/orders/{self.order.id}/confirm/'
            )
            force_authenticate(retry_request, user=self.user)
            retry_response = SalesOrderConfirmAPIView.as_view()(
                retry_request, pk=self.order.id
            )

        self.assertEqual(retry_response.status_code, status.HTTP_200_OK)
        self.assertEqual(retry_response.data["status"], SalesOrder.Status.CONFIRMED)
        self.assertEqual(stock_out_mock.call_count, 2)
        self.balance_1.refresh_from_db(using="inventory")
        self.assertEqual(self.balance_1.quantity, Decimal("18.000"))

    def test_cancellation_recovers_after_inventory_service_failure(self):
        from unittest.mock import patch
        from django.core.exceptions import ValidationError as DjangoValidationError

        confirm_request = self.factory.post(
            f'/api/sales/orders/{self.order.id}/confirm/'
        )
        force_authenticate(confirm_request, user=self.user)
        confirm_response = SalesOrderConfirmAPIView.as_view()(
            confirm_request, pk=self.order.id
        )
        self.assertEqual(confirm_response.status_code, status.HTTP_200_OK)

        from sales.views import stock_in_many as real_stock_in_many
        attempts = {"count": 0}

        def fail_once_then_run_stock_in(**kwargs):
            attempts["count"] += 1
            if attempts["count"] == 1:
                raise DjangoValidationError("Temporary inventory failure")
            return real_stock_in_many(**kwargs)

        with patch(
            "sales.views.stock_in_many",
            side_effect=fail_once_then_run_stock_in,
        ) as stock_in_mock:
            first_request = self.factory.post(
                f'/api/sales/orders/{self.order.id}/cancel/'
            )
            force_authenticate(first_request, user=self.user)
            first_response = SalesOrderCancelAPIView.as_view()(
                first_request, pk=self.order.id
            )

            self.assertEqual(first_response.status_code, status.HTTP_400_BAD_REQUEST)
            self.order.refresh_from_db(using="sales")
            self.assertEqual(
                self.order.status, SalesOrder.Status.CANCELLATION_PENDING
            )

            retry_request = self.factory.post(
                f'/api/sales/orders/{self.order.id}/cancel/'
            )
            force_authenticate(retry_request, user=self.user)
            retry_response = SalesOrderCancelAPIView.as_view()(
                retry_request, pk=self.order.id
            )

        self.assertEqual(retry_response.status_code, status.HTTP_200_OK)
        self.assertEqual(retry_response.data["status"], SalesOrder.Status.CANCELLED)
        self.assertEqual(stock_in_mock.call_count, 2)
        self.balance_1.refresh_from_db(using="inventory")
        self.assertEqual(self.balance_1.quantity, Decimal("20.000"))

    def test_confirmation_recovers_after_inventory_commit_before_sales_state_update(self):
        from unittest.mock import patch
        from django.core.exceptions import ValidationError as DjangoValidationError
        from inventory.services import stock_out_many as real_stock_out_many

        attempts = {"count": 0}

        def commit_inventory_then_fail(**kwargs):
            result = real_stock_out_many(**kwargs)
            attempts["count"] += 1
            if attempts["count"] == 1:
                raise DjangoValidationError("Simulated Sales failure after Inventory commit")
            return result

        with patch("sales.views.stock_out_many", side_effect=commit_inventory_then_fail):
            first_request = self.factory.post(
                f'/api/sales/orders/{self.order.id}/confirm/'
            )
            force_authenticate(first_request, user=self.user)
            first_response = SalesOrderConfirmAPIView.as_view()(
                first_request, pk=self.order.id
            )

            self.assertEqual(first_response.status_code, status.HTTP_400_BAD_REQUEST)
            self.order.refresh_from_db(using="sales")
            self.assertEqual(self.order.status, SalesOrder.Status.CONFIRMATION_PENDING)
            self.balance_1.refresh_from_db(using="inventory")
            self.assertEqual(self.balance_1.quantity, Decimal("18.000"))
            self.assertEqual(
                StockOperation.objects.using("inventory").filter(
                    company_id=1,
                    idempotency_key=f"sales-order-{self.order.pk}-confirm-v1",
                ).count(),
                1,
            )
            self.assertEqual(
                StockMovement.objects.using("inventory").filter(
                    reference=f"SO-{self.order.pk}-CONFIRM"
                ).count(),
                1,
            )

            retry_request = self.factory.post(
                f'/api/sales/orders/{self.order.id}/confirm/'
            )
            force_authenticate(retry_request, user=self.user)
            retry_response = SalesOrderConfirmAPIView.as_view()(
                retry_request, pk=self.order.id
            )

        self.assertEqual(retry_response.status_code, status.HTTP_200_OK, retry_response.data)
        self.assertEqual(retry_response.data["status"], SalesOrder.Status.CONFIRMED)
        self.order.refresh_from_db(using="sales")
        self.assertEqual(self.order.status, SalesOrder.Status.CONFIRMED)
        self.balance_1.refresh_from_db(using="inventory")
        self.assertEqual(self.balance_1.quantity, Decimal("18.000"))
        self.assertEqual(
            StockMovement.objects.using("inventory").filter(
                reference=f"SO-{self.order.pk}-CONFIRM"
            ).count(),
            1,
        )

    def test_cancellation_recovers_after_inventory_commit_before_sales_state_update(self):
        from unittest.mock import patch
        from django.core.exceptions import ValidationError as DjangoValidationError
        from inventory.services import stock_in_many as real_stock_in_many

        confirm_request = self.factory.post(
            f'/api/sales/orders/{self.order.id}/confirm/'
        )
        force_authenticate(confirm_request, user=self.user)
        confirm_response = SalesOrderConfirmAPIView.as_view()(
            confirm_request, pk=self.order.id
        )
        self.assertEqual(confirm_response.status_code, status.HTTP_200_OK)

        attempts = {"count": 0}

        def commit_inventory_then_fail(**kwargs):
            result = real_stock_in_many(**kwargs)
            attempts["count"] += 1
            if attempts["count"] == 1:
                raise DjangoValidationError("Simulated Sales failure after Inventory commit")
            return result

        with patch("sales.views.stock_in_many", side_effect=commit_inventory_then_fail):
            first_request = self.factory.post(
                f'/api/sales/orders/{self.order.id}/cancel/'
            )
            force_authenticate(first_request, user=self.user)
            first_response = SalesOrderCancelAPIView.as_view()(
                first_request, pk=self.order.id
            )

            self.assertEqual(first_response.status_code, status.HTTP_400_BAD_REQUEST)
            self.order.refresh_from_db(using="sales")
            self.assertEqual(self.order.status, SalesOrder.Status.CANCELLATION_PENDING)
            self.balance_1.refresh_from_db(using="inventory")
            self.assertEqual(self.balance_1.quantity, Decimal("20.000"))
            self.assertEqual(
                StockOperation.objects.using("inventory").filter(
                    company_id=1,
                    idempotency_key=f"sales-order-{self.order.pk}-cancel-v1",
                ).count(),
                1,
            )
            self.assertEqual(
                StockMovement.objects.using("inventory").filter(
                    reference=f"SO-{self.order.pk}-CANCEL"
                ).count(),
                1,
            )

            retry_request = self.factory.post(
                f'/api/sales/orders/{self.order.id}/cancel/'
            )
            force_authenticate(retry_request, user=self.user)
            retry_response = SalesOrderCancelAPIView.as_view()(
                retry_request, pk=self.order.id
            )

        self.assertEqual(retry_response.status_code, status.HTTP_200_OK, retry_response.data)
        self.assertEqual(retry_response.data["status"], SalesOrder.Status.CANCELLED)
        self.order.refresh_from_db(using="sales")
        self.assertEqual(self.order.status, SalesOrder.Status.CANCELLED)
        self.balance_1.refresh_from_db(using="inventory")
        self.assertEqual(self.balance_1.quantity, Decimal("20.000"))
        self.assertEqual(
            StockMovement.objects.using("inventory").filter(
                reference=f"SO-{self.order.pk}-CANCEL"
            ).count(),
            1,
        )

    def test_confirmation_remains_pending_without_default_warehouse_then_recovers(self):
        self.warehouse.is_default = False
        self.warehouse.save(using="inventory", update_fields=["is_default"])

        first_request = self.factory.post(
            f'/api/sales/orders/{self.order.id}/confirm/'
        )
        force_authenticate(first_request, user=self.user)
        first_response = SalesOrderConfirmAPIView.as_view()(
            first_request, pk=self.order.id
        )
        self.assertEqual(first_response.status_code, status.HTTP_400_BAD_REQUEST)
        self.order.refresh_from_db(using="sales")
        self.assertEqual(self.order.status, SalesOrder.Status.CONFIRMATION_PENDING)

        self.warehouse.is_default = True
        self.warehouse.save(using="inventory", update_fields=["is_default"])

        retry_request = self.factory.post(
            f'/api/sales/orders/{self.order.id}/confirm/'
        )
        force_authenticate(retry_request, user=self.user)
        retry_response = SalesOrderConfirmAPIView.as_view()(
            retry_request, pk=self.order.id
        )
        self.assertEqual(retry_response.status_code, status.HTTP_200_OK)
        self.assertEqual(retry_response.data["status"], SalesOrder.Status.CONFIRMED)

    def test_confirmation_remains_pending_after_insufficient_stock_then_recovers(self):
        self.balance_1.quantity = Decimal("1.000")
        self.balance_1.save(using="inventory", update_fields=["quantity"])

        first_request = self.factory.post(
            f'/api/sales/orders/{self.order.id}/confirm/'
        )
        force_authenticate(first_request, user=self.user)
        first_response = SalesOrderConfirmAPIView.as_view()(
            first_request, pk=self.order.id
        )
        self.assertEqual(first_response.status_code, status.HTTP_400_BAD_REQUEST)
        self.order.refresh_from_db(using="sales")
        self.assertEqual(self.order.status, SalesOrder.Status.CONFIRMATION_PENDING)
        self.balance_1.refresh_from_db(using="inventory")
        self.assertEqual(self.balance_1.quantity, Decimal("1.000"))

        self.balance_1.quantity = Decimal("20.000")
        self.balance_1.save(using="inventory", update_fields=["quantity"])

        retry_request = self.factory.post(
            f'/api/sales/orders/{self.order.id}/confirm/'
        )
        force_authenticate(retry_request, user=self.user)
        retry_response = SalesOrderConfirmAPIView.as_view()(
            retry_request, pk=self.order.id
        )
        self.assertEqual(retry_response.status_code, status.HTTP_200_OK)
        self.assertEqual(retry_response.data["status"], SalesOrder.Status.CONFIRMED)
        self.balance_1.refresh_from_db(using="inventory")
        self.assertEqual(self.balance_1.quantity, Decimal("18.000"))

    def test_confirmation_retry_after_inventory_success_does_not_deduct_twice(self):
        from inventory.services import stock_out_many

        operation, movements, created = stock_out_many(
            company_id=1,
            warehouse_id=self.warehouse.id,
            items=[{
                "product_id": self.product_1.id,
                "quantity": "2.000",
            }],
            idempotency_key=f"sales-order-{self.order.pk}-confirm-v1",
            created_by=self.user.id,
            reference=f"SO-{self.order.pk}-CONFIRM",
            notes=f"Stock deduction for sales order {self.order.order_number}",
        )
        self.assertTrue(created)
        self.assertEqual(len(movements), 1)
        self.order.status = SalesOrder.Status.CONFIRMATION_PENDING
        self.order.save(using="sales", update_fields=["status", "updated_at"])

        request = self.factory.post(
            f'/api/sales/orders/{self.order.id}/confirm/'
        )
        force_authenticate(request, user=self.user)
        response = SalesOrderConfirmAPIView.as_view()(
            request, pk=self.order.id
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["status"], SalesOrder.Status.CONFIRMED)
        self.balance_1.refresh_from_db(using="inventory")
        self.assertEqual(self.balance_1.quantity, Decimal("18.000"))
        self.assertEqual(
            StockMovement.objects.using("inventory").filter(
                operation=operation
            ).count(),
            1,
        )

    def test_cancellation_retry_after_inventory_success_does_not_restore_twice(self):
        from inventory.services import stock_out_many, stock_in_many

        confirm_key = f"sales-order-{self.order.pk}-confirm-v1"
        cancel_key = f"sales-order-{self.order.pk}-cancel-v1"
        stock_out_many(
            company_id=1,
            warehouse_id=self.warehouse.id,
            items=[{
                "product_id": self.product_1.id,
                "quantity": "2.000",
            }],
            idempotency_key=confirm_key,
            created_by=self.user.id,
            reference=f"SO-{self.order.pk}-CONFIRM",
            notes=f"Stock deduction for sales order {self.order.order_number}",
        )
        operation, movements, created = stock_in_many(
            company_id=1,
            warehouse_id=self.warehouse.id,
            items=[{
                "product_id": self.product_1.id,
                "quantity": "2.000",
            }],
            idempotency_key=cancel_key,
            created_by=self.user.id,
            reference=f"SO-{self.order.pk}-CANCEL",
            notes=f"Stock restoration for cancelled sales order {self.order.order_number}",
            allow_inactive_products=True,
        )
        self.assertTrue(created)
        self.assertEqual(len(movements), 1)
        self.order.status = SalesOrder.Status.CANCELLATION_PENDING
        self.order.save(using="sales", update_fields=["status", "updated_at"])

        request = self.factory.post(
            f'/api/sales/orders/{self.order.id}/cancel/'
        )
        force_authenticate(request, user=self.user)
        response = SalesOrderCancelAPIView.as_view()(
            request, pk=self.order.id
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["status"], SalesOrder.Status.CANCELLED)
        self.balance_1.refresh_from_db(using="inventory")
        self.assertEqual(self.balance_1.quantity, Decimal("20.000"))
        self.assertEqual(
            StockMovement.objects.using("inventory").filter(
                operation=operation
            ).count(),
            1,
        )

    def test_cancelled_order_cannot_be_cancelled_again(self):
        self.order.status = SalesOrder.Status.CANCELLED
        self.order.save(using='sales')

        request = self.factory.post(
            f'/api/sales/orders/{self.order.id}/cancel/'
        )
        force_authenticate(request, user=self.user)

        response = SalesOrderCancelAPIView.as_view()(
            request, pk=self.order.id
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_status_endpoint_cannot_access_another_company_order(self):
        other_order = SalesOrder.objects.using('sales').create(
            company_id=2,
            customer_id=20,
            order_number='SO-STATUS-OTHER',
            subtotal=Decimal('0.00'),
            discount=Decimal('0.00'),
            total=Decimal('0.00'),
            created_by=2
        )
        request = self.factory.post(
            f'/api/sales/orders/{other_order.id}/confirm/'
        )
        force_authenticate(request, user=self.user)

        response = SalesOrderConfirmAPIView.as_view()(
            request, pk=other_order.id
        )

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
        other_order.refresh_from_db(using='sales')
        self.assertEqual(other_order.status, SalesOrder.Status.DRAFT)

    def test_stale_draft_instance_cannot_delete_order_after_confirmation_started(self):
        # Simulate DRF loading a draft instance, then another request moving
        # the database row to CONFIRMATION_PENDING before destroy executes.
        stale_order = SalesOrder.objects.using("sales").get(pk=self.order.pk)
        self.order.status = SalesOrder.Status.CONFIRMATION_PENDING
        self.order.save(using="sales", update_fields=["status", "updated_at"])

        view = SalesOrderDetailAPIView()
        view.request = SimpleNamespace(
            user=SimpleNamespace(company_id=1)
        )

        with self.assertRaises(ValidationError):
            view.perform_destroy(stale_order)

        self.assertTrue(
            SalesOrder.objects.using("sales").filter(pk=self.order.pk).exists()
        )

    def test_confirmed_order_cannot_be_deleted(self):

        self.order.status = SalesOrder.Status.CONFIRMED
        self.order.save(using='sales')

        request = self.factory.delete(
            f'/api/sales/orders/{self.order.id}/'
        )

        force_authenticate(request, user=self.user)

        response = SalesOrderDetailAPIView.as_view()(
            request,
            pk=self.order.id
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST
        )

        self.assertTrue(
            SalesOrder.objects.using('sales').filter(
                id=self.order.id
            ).exists()
        )



# ==========================================
# POSTGRESQL CONCURRENCY REGRESSION TESTS
# ==========================================

class SalesOrderConcurrencyTests(SalesReferenceFixtureMixin, TransactionTestCase):
    """Exercise order lifecycle requests on independent database connections."""

    databases = {'sales', 'catalog', 'crm', 'inventory'}

    def setUp(self):
        self.create_reference_fixtures()
        from unittest.mock import patch

        permission_patcher = patch(
            "accounts.permissions.HasRolePermission.has_permission",
            return_value=True,
        )
        permission_patcher.start()
        self.addCleanup(permission_patcher.stop)

        self.user = SimpleNamespace(
            id=1,
            pk=1,
            company_id=1,
            is_authenticated=True,
        )
        self.factory = APIRequestFactory()
        self.warehouse = Warehouse.objects.using("inventory").create(
            company_id=1,
            name="Concurrency Test Warehouse",
            is_default=True,
            is_active=True,
        )
        self.balance = StockBalance.objects.using("inventory").create(
            company_id=1,
            warehouse=self.warehouse,
            product_id=self.product_1.id,
            quantity=Decimal("20.000"),
            minimum_stock=Decimal("0.000"),
        )
        self.order = self._create_order("SO-CONCURRENT-001", "2.000")

    def _create_order(self, order_number, quantity):
        order = SalesOrder.objects.using("sales").create(
            company_id=1,
            customer_id=self.customer.id,
            order_number=order_number,
            status=SalesOrder.Status.DRAFT,
            subtotal=Decimal("200.00"),
            discount=Decimal("0.00"),
            total=Decimal("200.00"),
            created_by=1,
        )
        SalesOrderItem.objects.using("sales").create(
            order=order,
            product_id=self.product_1.id,
            quantity=Decimal(quantity),
            unit_price=Decimal("100.00"),
            subtotal=Decimal("200.00"),
        )
        return order

    def _run_two_requests(self, view_class, action, order_ids):
        barrier = Barrier(2)

        def send(order_id):
            close_old_connections()
            try:
                barrier.wait(timeout=10)
                request = self.factory.post(
                    f"/api/sales/orders/{order_id}/{action}/"
                )
                force_authenticate(request, user=self.user)
                response = view_class.as_view()(request, pk=order_id)
                return response.status_code
            finally:
                close_old_connections()

        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [executor.submit(send, order_id) for order_id in order_ids]
            return [future.result(timeout=30) for future in futures]

    def test_two_concurrent_confirmations_deduct_stock_only_once(self):
        results = self._run_two_requests(
            SalesOrderConfirmAPIView,
            "confirm",
            [self.order.pk, self.order.pk],
        )

        self.assertIn(status.HTTP_200_OK, results)
        self.assertTrue(
            all(code in (status.HTTP_200_OK, status.HTTP_400_BAD_REQUEST) for code in results)
        )
        current = SalesOrder.objects.using("sales").get(pk=self.order.pk)
        self.assertEqual(current.status, SalesOrder.Status.CONFIRMED)
        self.balance.refresh_from_db(using="inventory")
        self.assertEqual(self.balance.quantity, Decimal("18.000"))
        self.assertEqual(
            StockOperation.objects.using("inventory").filter(
                company_id=1,
                idempotency_key=f"sales-order-{self.order.pk}-confirm-v1",
            ).count(),
            1,
        )
        self.assertEqual(
            StockMovement.objects.using("inventory").filter(
                reference=f"SO-{self.order.pk}-CONFIRM"
            ).count(),
            1,
        )

    def test_two_concurrent_cancellations_restore_stock_only_once(self):
        stock_out_many(
            company_id=1,
            warehouse_id=self.warehouse.pk,
            items=[{"product_id": self.product_1.id, "quantity": "2.000"}],
            idempotency_key=f"sales-order-{self.order.pk}-confirm-v1",
            created_by=1,
            reference=f"SO-{self.order.pk}-CONFIRM",
            notes="Seed confirmed order for concurrent cancellation test",
        )
        self.order.status = SalesOrder.Status.CONFIRMED
        self.order.save(using="sales", update_fields=["status", "updated_at"])

        results = self._run_two_requests(
            SalesOrderCancelAPIView,
            "cancel",
            [self.order.pk, self.order.pk],
        )

        self.assertIn(status.HTTP_200_OK, results)
        self.assertTrue(
            all(code in (status.HTTP_200_OK, status.HTTP_400_BAD_REQUEST) for code in results)
        )
        current = SalesOrder.objects.using("sales").get(pk=self.order.pk)
        self.assertEqual(current.status, SalesOrder.Status.CANCELLED)
        self.balance.refresh_from_db(using="inventory")
        self.assertEqual(self.balance.quantity, Decimal("20.000"))
        self.assertEqual(
            StockOperation.objects.using("inventory").filter(
                company_id=1,
                idempotency_key=f"sales-order-{self.order.pk}-cancel-v1",
            ).count(),
            1,
        )
        self.assertEqual(
            StockMovement.objects.using("inventory").filter(
                reference=f"SO-{self.order.pk}-CANCEL"
            ).count(),
            1,
        )

    def test_concurrent_confirmation_and_cancellation_leave_consistent_state(self):
        barrier = Barrier(2)

        def send(view_class, action):
            close_old_connections()
            try:
                barrier.wait(timeout=10)
                request = self.factory.post(
                    f"/api/sales/orders/{self.order.pk}/{action}/"
                )
                force_authenticate(request, user=self.user)
                response = view_class.as_view()(request, pk=self.order.pk)
                return response.status_code
            finally:
                close_old_connections()

        with ThreadPoolExecutor(max_workers=2) as executor:
            confirm_future = executor.submit(
                send, SalesOrderConfirmAPIView, "confirm"
            )
            cancel_future = executor.submit(
                send, SalesOrderCancelAPIView, "cancel"
            )
            results = [
                confirm_future.result(timeout=30),
                cancel_future.result(timeout=30),
            ]

        self.assertIn(status.HTTP_200_OK, results)
        self.assertTrue(
            all(code in (status.HTTP_200_OK, status.HTTP_400_BAD_REQUEST) for code in results)
        )
        current = SalesOrder.objects.using("sales").get(pk=self.order.pk)
        self.balance.refresh_from_db(using="inventory")
        movement_count = StockMovement.objects.using("inventory").count()
        if current.status == SalesOrder.Status.CANCELLED:
            self.assertEqual(self.balance.quantity, Decimal("20.000"))
            self.assertIn(movement_count, (0, 2))
        else:
            self.assertEqual(current.status, SalesOrder.Status.CONFIRMED)
            self.assertEqual(self.balance.quantity, Decimal("18.000"))
            self.assertEqual(movement_count, 1)

    def test_two_orders_competing_for_stock_cannot_oversell(self):
        self.balance.quantity = Decimal("3.000")
        self.balance.save(using="inventory", update_fields=["quantity"])
        second_order = self._create_order("SO-CONCURRENT-002", "2.000")

        results = self._run_two_requests(
            SalesOrderConfirmAPIView,
            "confirm",
            [self.order.pk, second_order.pk],
        )

        self.assertEqual(
            sorted(results),
            [status.HTTP_200_OK, status.HTTP_400_BAD_REQUEST],
        )
        statuses = list(
            SalesOrder.objects.using("sales")
            .filter(pk__in=[self.order.pk, second_order.pk])
            .values_list("status", flat=True)
        )
        self.assertEqual(statuses.count(SalesOrder.Status.CONFIRMED), 1)
        self.assertEqual(statuses.count(SalesOrder.Status.CONFIRMATION_PENDING), 1)
        self.balance.refresh_from_db(using="inventory")
        self.assertEqual(self.balance.quantity, Decimal("1.000"))
        self.assertEqual(
            StockMovement.objects.using("inventory").filter(
                movement_type=StockMovement.MovementType.OUT
            ).count(),
            1,
        )


class SalesOrderListFilterTests(APITestCase):
    databases = {"sales"}

    def setUp(self):
        from unittest.mock import patch

        self.user = SimpleNamespace(
            id=1, pk=1, company_id=1, is_authenticated=True
        )
        self.client.force_authenticate(user=self.user)
        patcher = patch(
            "accounts.permissions.HasRolePermission.has_permission",
            return_value=True,
        )
        patcher.start()
        self.addCleanup(patcher.stop)

        SalesOrder.objects.using("sales").create(
            company_id=1,
            customer_id=10,
            order_number="SO-FILTER-DRAFT",
            status=SalesOrder.Status.DRAFT,
            subtotal=Decimal("100.00"),
            discount=Decimal("0.00"),
            total=Decimal("100.00"),
            created_by=1,
        )
        SalesOrder.objects.using("sales").create(
            company_id=1,
            customer_id=20,
            order_number="SO-FILTER-CANCELLED",
            status=SalesOrder.Status.CANCELLED,
            subtotal=Decimal("50.00"),
            discount=Decimal("0.00"),
            total=Decimal("50.00"),
            created_by=1,
        )
        SalesOrder.objects.using("sales").create(
            company_id=2,
            customer_id=10,
            order_number="SO-FILTER-OTHER-TENANT",
            status=SalesOrder.Status.DRAFT,
            subtotal=Decimal("10.00"),
            discount=Decimal("0.00"),
            total=Decimal("10.00"),
            created_by=2,
        )

    def test_status_filter_returns_only_matching_company_orders(self):
        response = self.client.get("/api/sales/orders/?status=DRAFT")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(
            response.data[0]["order_number"],
            "SO-FILTER-DRAFT",
        )

    def test_customer_filter_returns_matching_orders(self):
        response = self.client.get("/api/sales/orders/?customer_id=20")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(
            response.data[0]["order_number"],
            "SO-FILTER-CANCELLED",
        )

    def test_invalid_status_is_rejected(self):
        response = self.client.get("/api/sales/orders/?status=UNKNOWN")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("status", response.data)

    def test_invalid_customer_id_is_rejected(self):
        response = self.client.get("/api/sales/orders/?customer_id=abc")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("customer_id", response.data)



class SalesInvoiceAndPaymentAPITests(SalesReferenceFixtureMixin, APITestCase):
    databases = {"default", "sales", "catalog", "crm"}

    def setUp(self):
        from unittest.mock import patch
        self.create_reference_fixtures()
        self.user = SimpleNamespace(id=7, pk=7, company_id=1, is_authenticated=True)
        self.client.force_authenticate(user=self.user)
        patcher = patch("accounts.permissions.HasRolePermission.has_permission", return_value=True)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.order = SalesOrder.objects.using("sales").create(
            company_id=1,
            customer_id=self.customer.pk,
            order_number="SO-INVOICE-001",
            status=SalesOrder.Status.CONFIRMED,
            subtotal=Decimal("200.00"),
            discount=Decimal("0.00"),
            total=Decimal("200.00"),
            created_by=7,
        )
        SalesOrderItem.objects.using("sales").create(
            order=self.order,
            product_id=self.product_1.pk,
            quantity=Decimal("2.000"),
            unit_price=Decimal("100.00"),
            subtotal=Decimal("200.00"),
        )

    def test_confirmed_order_creates_immutable_invoice_snapshot_once(self):
        response = self.client.post(
            f"/api/sales/orders/{self.order.pk}/invoice/",
            {"due_date": "2027-01-15"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertEqual(response.data["status"], "ISSUED")
        self.assertEqual(response.data["total"], Decimal("200.00"))
        self.assertEqual(response.data["items"][0]["product_name"], self.product_1.name)

        Product.objects.using("catalog").filter(pk=self.product_1.pk).update(name="Renamed later")
        retry = self.client.post(
            f"/api/sales/orders/{self.order.pk}/invoice/",
            {},
            format="json",
        )
        self.assertEqual(retry.status_code, status.HTTP_200_OK)
        self.assertEqual(retry.data["invoice_number"], response.data["invoice_number"])
        self.assertEqual(retry.data["items"][0]["product_name"], "Sales Test Product 1")
        self.assertEqual(SalesInvoice.objects.using("sales").filter(order=self.order).count(), 1)

    def test_invoice_payments_update_balance_and_are_idempotent(self):
        invoice_response = self.client.post(
            f"/api/sales/orders/{self.order.pk}/invoice/", {}, format="json"
        )
        invoice_id = invoice_response.data["id"]
        payload = {
            "amount": "75.00",
            "method": "BANK_TRANSFER",
            "reference": "BANK-REF-001",
            "idempotency_key": "payment-invoice-001",
        }
        first = self.client.post(
            f"/api/sales/invoices/{invoice_id}/payments/", payload, format="json"
        )
        self.assertEqual(first.status_code, status.HTTP_201_CREATED, first.data)
        invoice = SalesInvoice.objects.using("sales").get(pk=invoice_id)
        self.assertEqual(invoice.status, SalesInvoice.Status.PARTIALLY_PAID)
        self.assertEqual(invoice.amount_paid, Decimal("75.00"))

        retry = self.client.post(
            f"/api/sales/invoices/{invoice_id}/payments/", payload, format="json"
        )
        self.assertEqual(retry.status_code, status.HTTP_200_OK)
        self.assertEqual(InvoicePayment.objects.using("sales").filter(invoice=invoice).count(), 1)

        second = self.client.post(
            f"/api/sales/invoices/{invoice_id}/payments/",
            {
                "amount": "125.00",
                "method": "CASH",
                "idempotency_key": "payment-invoice-002",
            },
            format="json",
        )
        self.assertEqual(second.status_code, status.HTTP_201_CREATED, second.data)
        invoice.refresh_from_db(using="sales")
        self.assertEqual(invoice.status, SalesInvoice.Status.PAID)
        self.assertEqual(invoice.amount_paid, Decimal("200.00"))

    def test_payment_idempotency_rejects_changed_reference(self):
        invoice_response = self.client.post(
            f"/api/sales/orders/{self.order.pk}/invoice/", {}, format="json"
        )
        invoice_id = invoice_response.data["id"]
        payload = {
            "amount": "25.00",
            "method": "BANK_TRANSFER",
            "reference": "BANK-REF-ORIGINAL",
            "idempotency_key": "payment-reference-conflict",
        }
        first = self.client.post(
            f"/api/sales/invoices/{invoice_id}/payments/", payload, format="json"
        )
        self.assertEqual(first.status_code, status.HTTP_201_CREATED, first.data)

        changed_payload = {**payload, "reference": "BANK-REF-CHANGED"}
        retry = self.client.post(
            f"/api/sales/invoices/{invoice_id}/payments/",
            changed_payload,
            format="json",
        )
        self.assertEqual(retry.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("idempotency_key", retry.data)
        invoice = SalesInvoice.objects.using("sales").get(pk=invoice_id)
        self.assertEqual(invoice.amount_paid, Decimal("25.00"))
        self.assertEqual(InvoicePayment.objects.using("sales").filter(invoice=invoice).count(), 1)

    def test_payment_idempotency_rejects_changed_explicit_received_at(self):
        invoice_response = self.client.post(
            f"/api/sales/orders/{self.order.pk}/invoice/", {}, format="json"
        )
        invoice_id = invoice_response.data["id"]
        payload = {
            "amount": "30.00",
            "method": "CASH",
            "idempotency_key": "payment-time-conflict",
            "received_at": "2026-12-02T10:00:00+00:00",
        }
        first = self.client.post(
            f"/api/sales/invoices/{invoice_id}/payments/", payload, format="json"
        )
        self.assertEqual(first.status_code, status.HTTP_201_CREATED, first.data)

        changed_payload = {**payload, "received_at": "2026-12-02T11:00:00+00:00"}
        retry = self.client.post(
            f"/api/sales/invoices/{invoice_id}/payments/",
            changed_payload,
            format="json",
        )
        self.assertEqual(retry.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("idempotency_key", retry.data)
        invoice = SalesInvoice.objects.using("sales").get(pk=invoice_id)
        self.assertEqual(invoice.amount_paid, Decimal("30.00"))
        self.assertEqual(InvoicePayment.objects.using("sales").filter(invoice=invoice).count(), 1)

    def test_payment_idempotency_key_cannot_be_reused_for_another_invoice(self):
        first_invoice_response = self.client.post(
            f"/api/sales/orders/{self.order.pk}/invoice/", {}, format="json"
        )
        first_invoice_id = first_invoice_response.data["id"]
        first = self.client.post(
            f"/api/sales/invoices/{first_invoice_id}/payments/",
            {
                "amount": "25.00",
                "method": "CASH",
                "idempotency_key": "company-wide-payment-key",
            },
            format="json",
        )
        self.assertEqual(first.status_code, status.HTTP_201_CREATED, first.data)

        second_order = SalesOrder.objects.using("sales").create(
            company_id=1,
            customer_id=self.customer.pk,
            order_number="SO-INVOICE-SECOND",
            status=SalesOrder.Status.CONFIRMED,
            subtotal=Decimal("100.00"),
            discount=Decimal("0.00"),
            total=Decimal("100.00"),
            created_by=7,
        )
        second_invoice = SalesInvoice.objects.using("sales").create(
            company_id=1,
            order=second_order,
            customer_id=self.customer.pk,
            invoice_number="INV-SECOND-PAYMENT",
            status=SalesInvoice.Status.ISSUED,
            currency="MAD",
            customer_name=self.customer.name,
            subtotal=Decimal("100.00"),
            discount=Decimal("0.00"),
            tax_total=Decimal("0.00"),
            total=Decimal("100.00"),
            amount_paid=Decimal("0.00"),
        )
        conflict = self.client.post(
            f"/api/sales/invoices/{second_invoice.pk}/payments/",
            {
                "amount": "25.00",
                "method": "CASH",
                "idempotency_key": "company-wide-payment-key",
            },
            format="json",
        )
        self.assertEqual(conflict.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("idempotency_key", conflict.data)
        second_invoice.refresh_from_db(using="sales")
        self.assertEqual(second_invoice.amount_paid, Decimal("0.00"))
        self.assertEqual(
            InvoicePayment.objects.using("sales").filter(
                company_id=1, idempotency_key="company-wide-payment-key"
            ).count(),
            1,
        )

    def test_payment_cannot_exceed_outstanding_balance(self):
        invoice_response = self.client.post(
            f"/api/sales/orders/{self.order.pk}/invoice/", {}, format="json"
        )
        response = self.client.post(
            f"/api/sales/invoices/{invoice_response.data['id']}/payments/",
            {
                "amount": "200.01",
                "method": "CASH",
                "idempotency_key": "payment-over-invoice",
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        invoice = SalesInvoice.objects.using("sales").get(pk=invoice_response.data["id"])
        self.assertEqual(invoice.amount_paid, Decimal("0.00"))

    def test_foreign_company_invoice_is_hidden_from_list_pdf_and_payment_actions(self):
        from django.utils import timezone

        foreign_order = SalesOrder.objects.using("sales").create(
            company_id=2,
            customer_id=22,
            order_number="SO-FOREIGN-INVOICE-001",
            status=SalesOrder.Status.CONFIRMED,
            subtotal=Decimal("90.00"),
            discount=Decimal("0.00"),
            total=Decimal("90.00"),
            created_by=22,
        )
        foreign_invoice = SalesInvoice.objects.using("sales").create(
            company_id=2,
            order=foreign_order,
            customer_id=22,
            invoice_number="INV-FOREIGN-001",
            status=SalesInvoice.Status.ISSUED,
            currency="MAD",
            customer_name="Company Two Private Customer",
            issue_date=timezone.localdate(),
            subtotal=Decimal("90.00"),
            discount=Decimal("0.00"),
            tax_total=Decimal("0.00"),
            total=Decimal("90.00"),
            amount_paid=Decimal("0.00"),
        )

        listing = self.client.get("/api/sales/invoices/")
        self.assertEqual(listing.status_code, status.HTTP_200_OK, listing.data)
        returned_ids = [row["id"] for row in listing.data]
        self.assertNotIn(foreign_invoice.pk, returned_ids)

        pdf = self.client.get(f"/api/sales/invoices/{foreign_invoice.pk}/pdf/")
        self.assertEqual(pdf.status_code, status.HTTP_404_NOT_FOUND)

        payment = self.client.post(
            f"/api/sales/invoices/{foreign_invoice.pk}/payments/",
            {
                "amount": "10.00",
                "method": "CASH",
                "idempotency_key": "foreign-invoice-payment-attempt",
            },
            format="json",
        )
        self.assertEqual(payment.status_code, status.HTTP_404_NOT_FOUND)
        foreign_invoice.refresh_from_db(using="sales")
        self.assertEqual(foreign_invoice.amount_paid, Decimal("0.00"))
        self.assertFalse(
            InvoicePayment.objects.using("sales").filter(
                company_id=1,
                idempotency_key="foreign-invoice-payment-attempt",
            ).exists()
        )


class SalesInvoiceVoidAPITests(SalesReferenceFixtureMixin, APITestCase):
    databases = {"default", "sales", "catalog", "crm"}

    def setUp(self):
        from unittest.mock import patch
        self.create_reference_fixtures()
        self.user = SimpleNamespace(id=7, pk=7, company_id=1, is_authenticated=True)
        self.client.force_authenticate(user=self.user)
        patcher = patch("accounts.permissions.HasRolePermission.has_permission", return_value=True)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.order = SalesOrder.objects.using("sales").create(
            company_id=1, customer_id=self.customer.pk, order_number="SO-VOID-001",
            status=SalesOrder.Status.CONFIRMED, subtotal=Decimal("200.00"),
            discount=Decimal("0.00"), total=Decimal("200.00"), created_by=7,
        )
        self.invoice = SalesInvoice.objects.using("sales").create(
            company_id=1, order=self.order, customer_id=self.customer.pk,
            invoice_number="INV-VOID-001", status=SalesInvoice.Status.ISSUED,
            currency="MAD", customer_name=self.customer.name, subtotal=Decimal("200.00"),
            discount=Decimal("0.00"), tax_total=Decimal("0.00"), total=Decimal("200.00"),
            amount_paid=Decimal("0.00"),
        )

    def test_unpaid_invoice_can_be_voided_and_reason_is_audited(self):
        response = self.client.post(
            f"/api/sales/invoices/{self.invoice.pk}/void/",
            {"reason": "Issued in error"}, format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.invoice.refresh_from_db(using="sales")
        self.assertEqual(self.invoice.status, SalesInvoice.Status.VOID)
        event = AuditEvent.objects.using("default").get(
            action="SALES.INVOICE_VOIDED", resource=f"sales/invoices/{self.invoice.pk}"
        )
        self.assertEqual(event.metadata["reason"], "Issued in error")

    def test_void_requires_reason(self):
        response = self.client.post(
            f"/api/sales/invoices/{self.invoice.pk}/void/", {}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.invoice.refresh_from_db(using="sales")
        self.assertEqual(self.invoice.status, SalesInvoice.Status.ISSUED)

    def test_paid_invoice_cannot_be_voided(self):
        self.invoice.amount_paid = Decimal("25.00")
        self.invoice.status = SalesInvoice.Status.PARTIALLY_PAID
        self.invoice.save(using="sales", update_fields=["amount_paid", "status"])
        response = self.client.post(
            f"/api/sales/invoices/{self.invoice.pk}/void/",
            {"reason": "Customer dispute"}, format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.invoice.refresh_from_db(using="sales")
        self.assertEqual(self.invoice.status, SalesInvoice.Status.PARTIALLY_PAID)

    def test_foreign_company_invoice_cannot_be_voided(self):
        foreign_order = SalesOrder.objects.using("sales").create(
            company_id=2, customer_id=22, order_number="SO-VOID-FOREIGN",
            status=SalesOrder.Status.CONFIRMED, subtotal=Decimal("50.00"),
            discount=Decimal("0.00"), total=Decimal("50.00"),
        )
        foreign = SalesInvoice.objects.using("sales").create(
            company_id=2, order=foreign_order, customer_id=22,
            invoice_number="INV-VOID-FOREIGN", status=SalesInvoice.Status.ISSUED,
            currency="MAD", customer_name="Foreign", subtotal=Decimal("50.00"),
            discount=Decimal("0.00"), tax_total=Decimal("0.00"), total=Decimal("50.00"),
            amount_paid=Decimal("0.00"),
        )
        response = self.client.post(
            f"/api/sales/invoices/{foreign.pk}/void/",
            {"reason": "Unauthorized attempt"}, format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
        foreign.refresh_from_db(using="sales")
        self.assertEqual(foreign.status, SalesInvoice.Status.ISSUED)
