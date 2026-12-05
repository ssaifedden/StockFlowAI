from decimal import Decimal

from django.core.exceptions import ValidationError
from django.test import TestCase

from rest_framework.test import APITestCase
from rest_framework import status

from accounts.models import User
from catalog.models import Category, Product

from .models import Warehouse, StockBalance, StockMovement, StockTransfer, StockCount
from .services import stock_in, complete_stock_count
from .models import StockOperation
from inventory.services import stock_out_many


class CatalogProductFixtureMixin:
    def create_catalog_products(self):
        category = Category.objects.using('catalog').create(
            company_id=1,
            name='Inventory Test Category'
        )
        self.product_1 = Product.objects.using('catalog').create(
            company_id=1,
            category=category,
            name='Inventory Test Product 1',
            sku='INV-TEST-1',
            purchase_price=Decimal('1.00'),
            selling_price=Decimal('2.00')
        )
        self.product_2 = Product.objects.using('catalog').create(
            company_id=1,
            category=category,
            name='Inventory Test Product 2',
            sku='INV-TEST-2',
            purchase_price=Decimal('1.00'),
            selling_price=Decimal('2.00')
        )


# =====================================================
# SERVICE LAYER TESTS
# =====================================================

class StockInServiceTest(CatalogProductFixtureMixin, TestCase):

    databases = {'default', 'inventory', 'catalog'}

    def setUp(self):
        self.create_catalog_products()
        self.warehouse = Warehouse.objects.using('inventory').create(
            company_id=1,
            name='Test Warehouse',
            address='Settat',
            is_default=True,
            is_active=True
        )

        self.balance = StockBalance.objects.using('inventory').create(
            company_id=1,
            warehouse=self.warehouse,
            product_id=self.product_1.id,
            quantity=Decimal('50.000'),
            minimum_stock=Decimal('10.000')
        )

    def test_stock_in_rejects_product_from_another_company(self):
        other_category = Category.objects.using('catalog').create(
            company_id=2,
            name='Other Company Inventory Category'
        )
        other_product = Product.objects.using('catalog').create(
            company_id=2,
            category=other_category,
            name='Other Company Inventory Product',
            sku='OTHER-INV-1',
            purchase_price=Decimal('1.00'),
            selling_price=Decimal('2.00')
        )

        with self.assertRaises(ValidationError):
            stock_in(
                company_id=1,
                warehouse_id=self.warehouse.id,
                product_id=other_product.id,
                quantity=Decimal('1.000')
            )

        self.assertEqual(
            StockMovement.objects.using('inventory').count(),
            0
        )

    def test_stock_in_rejects_nonexistent_product(self):
        with self.assertRaises(ValidationError):
            stock_in(
                company_id=1,
                warehouse_id=self.warehouse.id,
                product_id=987654321,
                quantity=Decimal("1.000"),
            )

        self.assertEqual(
            StockMovement.objects.using("inventory").count(),
            0,
        )

    def test_stock_in_updates_balance_and_creates_movement(self):
        movement = stock_in(
            company_id=1,
            warehouse_id=self.warehouse.id,
            product_id=self.product_1.id,
            quantity=Decimal('20.000')
        )

        self.balance.refresh_from_db(using='inventory')

        self.assertEqual(
            self.balance.quantity,
            Decimal('70.000')
        )

        self.assertEqual(movement.movement_type, 'IN')
        self.assertEqual(movement.quantity_before, Decimal('50.000'))
        self.assertEqual(movement.quantity_after, Decimal('70.000'))

    def test_stock_out_updates_balance_and_creates_movement(self):
        from .services import stock_out

        movement = stock_out(
            company_id=1,
            warehouse_id=self.warehouse.id,
            product_id=self.product_1.id,
            quantity=Decimal('15.000')
        )

        self.balance.refresh_from_db(using='inventory')

        self.assertEqual(
            self.balance.quantity,
            Decimal('35.000')
        )

        self.assertEqual(movement.movement_type, 'OUT')
        self.assertEqual(movement.quantity_before, Decimal('50.000'))
        self.assertEqual(movement.quantity_after, Decimal('35.000'))

    def test_stock_adjustment_updates_balance_and_creates_movement(self):
        from .services import stock_adjustment

        movement = stock_adjustment(
            company_id=1,
            warehouse_id=self.warehouse.id,
            product_id=self.product_1.id,
            new_quantity=Decimal('40.000')
        )

        self.balance.refresh_from_db(using='inventory')

        self.assertEqual(
            self.balance.quantity,
            Decimal('40.000')
        )

        self.assertEqual(movement.movement_type, 'ADJUSTMENT')
        self.assertEqual(movement.quantity_before, Decimal('50.000'))
        self.assertEqual(movement.quantity_after, Decimal('40.000'))

    def test_stock_out_rejects_insufficient_stock(self):
        from .services import stock_out

        with self.assertRaises(ValidationError):
            stock_out(
                company_id=1,
                warehouse_id=self.warehouse.id,
                product_id=self.product_1.id,
                quantity=Decimal('100.000')
            )

        self.balance.refresh_from_db(using='inventory')

        self.assertEqual(
            self.balance.quantity,
            Decimal('50.000')
        )

        self.assertEqual(
            StockMovement.objects.using('inventory').count(),
            0
        )

    def test_stock_adjustment_rejects_unchanged_quantity(self):
        from .services import stock_adjustment

        with self.assertRaises(ValidationError):
            stock_adjustment(
                company_id=1,
                warehouse_id=self.warehouse.id,
                product_id=self.product_1.id,
                new_quantity=Decimal('50.000')
            )

        self.balance.refresh_from_db(using='inventory')

        self.assertEqual(
            self.balance.quantity,
            Decimal('50.000')
        )

        self.assertEqual(
            StockMovement.objects.using('inventory').count(),
            0
        )


# =====================================================
# STOCK IN API TESTS
# =====================================================

class StockInAPIValidationTest(CatalogProductFixtureMixin, APITestCase):

    databases = {'default', 'inventory', 'catalog'}

    def setUp(self):
        self.create_catalog_products()
        self.url = '/api/inventory/stock-in/'

        self.user = User(
            email='inventory-test@example.com',
            full_name='Inventory Test User',
            company_id=1,
            is_active=True
        )

        self.client.force_authenticate(user=self.user)
        from unittest.mock import patch
        patcher = patch(
            "accounts.permissions.HasRolePermission.has_permission",
            return_value=True,
        )
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_stock_in_rejects_zero_quantity(self):

        response = self.client.post(
            self.url,
            {
                'company_id': 1,
                'warehouse_id': 1,
                'product_id': self.product_1.id,
                'quantity': '0.000',
                'reference': 'TEST-API-001',
                'notes': 'Zero quantity validation test'
            },
            format='json'
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST
        )


# =====================================================
# STOCK OUT API TESTS
# =====================================================

class StockOutAPIValidationTest(CatalogProductFixtureMixin, APITestCase):

    databases = {'default', 'inventory', 'catalog'}

    def setUp(self):
        self.create_catalog_products()
        self.url = '/api/inventory/stock-out/'

        self.user = User(
            email='inventory-test@example.com',
            full_name='Inventory Test User',
            company_id=1,
            is_active=True
        )

        self.client.force_authenticate(user=self.user)
        from unittest.mock import patch
        patcher = patch(
            "accounts.permissions.HasRolePermission.has_permission",
            return_value=True,
        )
        patcher.start()
        self.addCleanup(patcher.stop)

        self.warehouse = Warehouse.objects.using('inventory').create(
            company_id=1,
            name='Stock Out Test Warehouse',
            is_default=True,
            is_active=True
        )

        self.balance = StockBalance.objects.using('inventory').create(
            company_id=1,
            warehouse=self.warehouse,
            product_id=self.product_1.id,
            quantity=Decimal('10.000'),
            minimum_stock=Decimal('2.000')
        )

    def test_stock_out_rejects_zero_quantity(self):

        response = self.client.post(
            self.url,
            {
                'company_id': 1,
                'warehouse_id': self.warehouse.id,
                'product_id': self.product_1.id,
                'quantity': '0.000',
                'reference': 'TEST-API-OUT-001',
                'notes': 'Zero quantity validation test'
            },
            format='json'
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST
        )

    def test_stock_out_rejects_insufficient_stock(self):

        response = self.client.post(
            self.url,
            {
                'company_id': 1,
                'warehouse_id': self.warehouse.id,
                'product_id': self.product_1.id,
                'quantity': '100.000',
                'reference': 'TEST-OUT-INSUFFICIENT',
                'notes': 'Insufficient stock API test'
            },
            format='json'
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST
        )

        self.balance.refresh_from_db(using='inventory')

        self.assertEqual(
            self.balance.quantity,
            Decimal('10.000')
        )

        self.assertEqual(
            StockMovement.objects.using('inventory').count(),
            0
        )


# =====================================================
# STOCK ADJUSTMENT API TESTS
# =====================================================

class StockAdjustmentAPIValidationTest(CatalogProductFixtureMixin, APITestCase):

    databases = {'default', 'inventory', 'catalog'}

    def setUp(self):
        self.create_catalog_products()
        self.url = '/api/inventory/stock-adjustment/'

        self.user = User(
            email='inventory-test@example.com',
            full_name='Inventory Test User',
            company_id=1,
            is_active=True
        )

        self.client.force_authenticate(user=self.user)
        from unittest.mock import patch
        patcher = patch(
            "accounts.permissions.HasRolePermission.has_permission",
            return_value=True,
        )
        patcher.start()
        self.addCleanup(patcher.stop)

        self.warehouse = Warehouse.objects.using('inventory').create(
            company_id=1,
            name='Adjustment Test Warehouse',
            is_default=True,
            is_active=True
        )

        self.balance = StockBalance.objects.using('inventory').create(
            company_id=1,
            warehouse=self.warehouse,
            product_id=self.product_1.id,
            quantity=Decimal('50.000'),
            minimum_stock=Decimal('10.000')
        )

    def test_adjustment_rejects_unchanged_quantity(self):

        response = self.client.post(
            self.url,
            {
                'company_id': 1,
                'warehouse_id': self.warehouse.id,
                'product_id': self.product_1.id,
                'new_quantity': '50.000',
                'reference': 'TEST-ADJ-001',
                'notes': 'Unchanged quantity validation test'
            },
            format='json'
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST
        )

        self.balance.refresh_from_db(using='inventory')

        self.assertEqual(
            self.balance.quantity,
            Decimal('50.000')
        )

        self.assertEqual(
            StockMovement.objects.using('inventory').count(),
            0
        )


# =====================================================
# MULTIPLE STOCK OUT SERVICE TESTS
# =====================================================

class StockOutManyBulkServiceTest(CatalogProductFixtureMixin, TestCase):
    databases = {'default', 'inventory', 'catalog'}

    def setUp(self):
        self.create_catalog_products()
        from .services import stock_out_many

        self.stock_out_many = stock_out_many

        self.warehouse = Warehouse.objects.using('inventory').create(
            company_id=1,
            name='Bulk Test Warehouse',
            is_default=True,
            is_active=True
        )

        self.balance_1 = StockBalance.objects.using('inventory').create(
            company_id=1,
            warehouse=self.warehouse,
            product_id=self.product_1.id,
            quantity=Decimal('50.000'),
            minimum_stock=Decimal('5.000')
        )

        self.balance_2 = StockBalance.objects.using('inventory').create(
            company_id=1,
            warehouse=self.warehouse,
            product_id=self.product_2.id,
            quantity=Decimal('30.000'),
            minimum_stock=Decimal('5.000')
        )

    def test_stock_out_many_deducts_multiple_products(self):

        operation, movements, created = self.stock_out_many(
            company_id=1,
            warehouse_id=self.warehouse.id,
            items=[
                {'product_id': self.product_1.id, 'quantity': '10.000'},
                {'product_id': self.product_2.id, 'quantity': '5.000'}
            ],
            idempotency_key='TEST-BULK-001'
        )

        self.balance_1.refresh_from_db(using='inventory')
        self.balance_2.refresh_from_db(using='inventory')

        self.assertTrue(created)
        self.assertEqual(len(movements), 2)

        self.assertEqual(self.balance_1.quantity, Decimal('40.000'))
        self.assertEqual(self.balance_2.quantity, Decimal('25.000'))

        self.assertEqual(operation.operation_type, 'STOCK_OUT')

        self.assertEqual(
            StockMovement.objects.using('inventory').count(),
            2
        )

    def test_stock_out_many_is_idempotent(self):

        items = [
            {'product_id': self.product_1.id, 'quantity': '10.000'},
            {'product_id': self.product_2.id, 'quantity': '5.000'}
        ]

        first_operation, first_movements, first_created = (
            self.stock_out_many(
                company_id=1,
                warehouse_id=self.warehouse.id,
                items=items,
                idempotency_key='TEST-BULK-002'
            )
        )

        second_operation, second_movements, second_created = (
            self.stock_out_many(
                company_id=1,
                warehouse_id=self.warehouse.id,
                items=items,
                idempotency_key='TEST-BULK-002'
            )
        )

        self.balance_1.refresh_from_db(using='inventory')
        self.balance_2.refresh_from_db(using='inventory')

        self.assertTrue(first_created)
        self.assertFalse(second_created)

        self.assertEqual(first_operation.id, second_operation.id)

        self.assertEqual(len(first_movements), 2)
        self.assertEqual(len(second_movements), 2)

        self.assertEqual(self.balance_1.quantity, Decimal('40.000'))
        self.assertEqual(self.balance_2.quantity, Decimal('25.000'))

        self.assertEqual(
            StockMovement.objects.using('inventory').count(),
            2
        )

    def test_stock_out_many_rejects_reused_key_with_different_data(self):

        self.stock_out_many(
            company_id=1,
            warehouse_id=self.warehouse.id,
            items=[
                {'product_id': self.product_1.id, 'quantity': '10.000'}
            ],
            idempotency_key='TEST-BULK-003'
        )

        with self.assertRaises(ValidationError):

            self.stock_out_many(
                company_id=1,
                warehouse_id=self.warehouse.id,
                items=[
                    {'product_id': self.product_1.id, 'quantity': '20.000'}
                ],
                idempotency_key='TEST-BULK-003'
            )

        self.balance_1.refresh_from_db(using='inventory')

        self.assertEqual(
            self.balance_1.quantity,
            Decimal('40.000')
        )

        self.assertEqual(
            StockMovement.objects.using('inventory').count(),
            1
        )

    def test_stock_out_many_is_atomic_when_stock_is_insufficient(self):

        with self.assertRaises(ValidationError):

            self.stock_out_many(
                company_id=1,
                warehouse_id=self.warehouse.id,
                items=[
                    {'product_id': self.product_1.id, 'quantity': '10.000'},
                    {'product_id': self.product_2.id, 'quantity': '100.000'}
                ],
                idempotency_key='TEST-BULK-004'
            )

        self.balance_1.refresh_from_db(using='inventory')
        self.balance_2.refresh_from_db(using='inventory')

        self.assertEqual(self.balance_1.quantity, Decimal('50.000'))
        self.assertEqual(self.balance_2.quantity, Decimal('30.000'))

        self.assertEqual(
            StockMovement.objects.using('inventory').count(),
            0
        )

    def test_stock_out_many_rejects_duplicate_products(self):

        with self.assertRaises(ValidationError):

            self.stock_out_many(
                company_id=1,
                warehouse_id=self.warehouse.id,
                items=[
                    {'product_id': self.product_1.id, 'quantity': '5.000'},
                    {'product_id': self.product_1.id, 'quantity': '3.000'}
                ],
                idempotency_key='TEST-BULK-005'
            )

        self.balance_1.refresh_from_db(using='inventory')

        self.assertEqual(
            self.balance_1.quantity,
            Decimal('50.000')
        )

        self.assertEqual(
            StockMovement.objects.using('inventory').count(),
            0
        )



# =====================================================
# STOCK OUT MANY TESTS
# =====================================================
class StockOutManyServiceTest(CatalogProductFixtureMixin, TestCase):

    databases = {'default', 'inventory', 'catalog'}

    def setUp(self):
        self.create_catalog_products()
        self.company_id = 1

        self.warehouse = Warehouse.objects.using('inventory').create(
            company_id=self.company_id,
            name="Main Warehouse",
            address="Casablanca",
            is_default=True,
            is_active=True
        )

        self.balance_1 = StockBalance.objects.using('inventory').create(
            company_id=self.company_id,
            warehouse=self.warehouse,
            product_id=self.product_1.id,
            quantity=Decimal('50.000'),
            minimum_stock=Decimal('5.000')
        )

        self.balance_2 = StockBalance.objects.using('inventory').create(
            company_id=self.company_id,
            warehouse=self.warehouse,
            product_id=self.product_2.id,
            quantity=Decimal('30.000'),
            minimum_stock=Decimal('5.000')
        )

    def test_stock_out_many_success(self):
        operation, movements, created = stock_out_many(
            company_id=self.company_id,
            warehouse_id=self.warehouse.id,
            items=[
                {'product_id': self.product_1.id, 'quantity': '5'},
                {'product_id': self.product_2.id, 'quantity': '10'},
            ],
            idempotency_key='test-success-001',
            reference='ORDER-001',
            notes='Test stock out'
        )

        self.assertTrue(created)
        self.assertEqual(len(movements), 2)

        self.balance_1.refresh_from_db(using='inventory')
        self.balance_2.refresh_from_db(using='inventory')

        self.assertEqual(self.balance_1.quantity, Decimal('45.000'))
        self.assertEqual(self.balance_2.quantity, Decimal('20.000'))

    def test_stock_out_many_same_key_same_data_returns_existing_operation(self):
        items = [
            {'product_id': self.product_1.id, 'quantity': '5'},
            {'product_id': self.product_2.id, 'quantity': '10'},
        ]

        first_operation, first_movements, first_created = stock_out_many(
            company_id=self.company_id,
            warehouse_id=self.warehouse.id,
            items=items,
            idempotency_key='test-replay-001',
            reference='ORDER-001',
            notes='Test replay'
        )

        second_operation, second_movements, second_created = stock_out_many(
            company_id=self.company_id,
            warehouse_id=self.warehouse.id,
            items=items,
            idempotency_key='test-replay-001',
            reference='ORDER-001',
            notes='Test replay'
        )

        self.assertTrue(first_created)
        self.assertFalse(second_created)

        self.assertEqual(first_operation.id, second_operation.id)
        self.assertEqual(len(first_movements), len(second_movements))

        self.balance_1.refresh_from_db(using='inventory')
        self.balance_2.refresh_from_db(using='inventory')

        # Stock must only be deducted once.
        self.assertEqual(self.balance_1.quantity, Decimal('45.000'))
        self.assertEqual(self.balance_2.quantity, Decimal('20.000'))

    def test_idempotent_retry_survives_product_deactivation(self):
        items = [{"product_id": self.product_1.id, "quantity": "5.000"}]
        first_operation, first_movements, created = stock_out_many(
            company_id=self.company_id,
            warehouse_id=self.warehouse.id,
            items=items,
            idempotency_key="test-deactivated-retry-001",
        )
        self.assertTrue(created)

        Product.objects.using("catalog").filter(pk=self.product_1.id).update(is_active=False)

        retry_operation, retry_movements, retry_created = stock_out_many(
            company_id=self.company_id,
            warehouse_id=self.warehouse.id,
            items=items,
            idempotency_key="test-deactivated-retry-001",
        )

        self.assertFalse(retry_created)
        self.assertEqual(retry_operation.id, first_operation.id)
        self.assertEqual(len(retry_movements), len(first_movements))
        self.balance_1.refresh_from_db(using="inventory")
        self.assertEqual(self.balance_1.quantity, Decimal("45.000"))

    def test_stock_out_many_same_key_different_quantity_raises_error(self):
        stock_out_many(
            company_id=self.company_id,
            warehouse_id=self.warehouse.id,
            items=[
                {'product_id': self.product_1.id, 'quantity': '5'},
            ],
            idempotency_key='test-conflict-001'
        )

        with self.assertRaises(ValidationError):
            stock_out_many(
                company_id=self.company_id,
                warehouse_id=self.warehouse.id,
                items=[
                    {'product_id': self.product_1.id, 'quantity': '10'},
                ],
                idempotency_key='test-conflict-001'
            )

    def test_stock_out_many_different_reference_raises_error(self):
        stock_out_many(
            company_id=self.company_id,
            warehouse_id=self.warehouse.id,
            items=[
                {'product_id': self.product_1.id, 'quantity': '5'},
            ],
            idempotency_key='test-reference-001',
            reference='ORDER-001',
            notes='Same notes'
        )

        with self.assertRaises(ValidationError):
            stock_out_many(
                company_id=self.company_id,
                warehouse_id=self.warehouse.id,
                items=[
                    {'product_id': self.product_1.id, 'quantity': '5'},
                ],
                idempotency_key='test-reference-001',
                reference='ORDER-002',
                notes='Same notes'
            )

    def test_stock_out_many_different_notes_raises_error(self):
        stock_out_many(
            company_id=self.company_id,
            warehouse_id=self.warehouse.id,
            items=[
                {'product_id': self.product_1.id, 'quantity': '5'},
            ],
            idempotency_key='test-notes-001',
            reference='ORDER-001',
            notes='First notes'
        )

        with self.assertRaises(ValidationError):
            stock_out_many(
                company_id=self.company_id,
                warehouse_id=self.warehouse.id,
                items=[
                    {'product_id': self.product_1.id, 'quantity': '5'},
                ],
                idempotency_key='test-notes-001',
                reference='ORDER-001',
                notes='Different notes'
            )

    def test_stock_out_many_insufficient_stock_does_not_deduct_anything(self):
        with self.assertRaises(ValidationError):
            stock_out_many(
                company_id=self.company_id,
                warehouse_id=self.warehouse.id,
                items=[
                    {'product_id': self.product_1.id, 'quantity': '5'},
                    {'product_id': self.product_2.id, 'quantity': '100'},
                ],
                idempotency_key='test-insufficient-001'
            )

        self.balance_1.refresh_from_db(using='inventory')
        self.balance_2.refresh_from_db(using='inventory')

        # Neither product should be deducted.
        self.assertEqual(self.balance_1.quantity, Decimal('50.000'))
        self.assertEqual(self.balance_2.quantity, Decimal('30.000'))

    def test_stock_out_many_rejects_empty_items(self):
        with self.assertRaises(ValidationError):
            stock_out_many(
                company_id=self.company_id,
                warehouse_id=self.warehouse.id,
                items=[],
                idempotency_key='test-empty-001'
            )

    def test_stock_out_many_rejects_duplicate_products(self):
        with self.assertRaises(ValidationError):
            stock_out_many(
                company_id=self.company_id,
                warehouse_id=self.warehouse.id,
                items=[
                    {'product_id': self.product_1.id, 'quantity': '5'},
                    {'product_id': self.product_1.id, 'quantity': '10'},
                ],
                idempotency_key='test-duplicate-001'
            )

    def test_stock_out_many_rejects_zero_quantity(self):
        with self.assertRaises(ValidationError):
            stock_out_many(
                company_id=self.company_id,
                warehouse_id=self.warehouse.id,
                items=[
                    {'product_id': self.product_1.id, 'quantity': '0'},
                ],
                idempotency_key='test-zero-001'
            )

    def test_stock_out_many_rejects_negative_quantity(self):
        with self.assertRaises(ValidationError):
            stock_out_many(
                company_id=self.company_id,
                warehouse_id=self.warehouse.id,
                items=[
                    {'product_id': self.product_1.id, 'quantity': '-5'},
                ],
                idempotency_key='test-negative-001'
            )

    def test_stock_out_many_rejects_invalid_product_id(self):
        with self.assertRaises(ValidationError):
            stock_out_many(
                company_id=self.company_id,
                warehouse_id=self.warehouse.id,
                items=[
                    {'product_id': 'invalid', 'quantity': '5'},
                ],
                idempotency_key='test-invalid-product-001'
            )

    def test_stock_out_many_rejects_invalid_idempotency_key(self):
        with self.assertRaises(ValidationError):
            stock_out_many(
                company_id=self.company_id,
                warehouse_id=self.warehouse.id,
                items=[
                    {'product_id': self.product_1.id, 'quantity': '5'},
                ],
                idempotency_key=''
            )

# =====================================================
# STOCK IN MANY SERVICE TESTS
# =====================================================

class StockInManyServiceTest(CatalogProductFixtureMixin, TestCase):
    databases = {'default', 'inventory', 'catalog'}

    def setUp(self):
        self.create_catalog_products()
        self.warehouse = Warehouse.objects.using('inventory').create(
            company_id=1,
            name='Bulk Stock In Warehouse',
            is_default=True,
            is_active=True,
        )

    def test_stock_in_many_adds_multiple_products(self):
        from .services import stock_in_many

        operation, movements, created = stock_in_many(
            company_id=1,
            warehouse_id=self.warehouse.id,
            items=[
                {'product_id': self.product_1.id, 'quantity': '7.000'},
                {'product_id': self.product_2.id, 'quantity': '4.000'},
            ],
            idempotency_key='TEST-STOCK-IN-MANY-001',
        )

        self.assertTrue(created)
        self.assertEqual(operation.operation_type, StockOperation.OperationType.STOCK_IN)
        self.assertEqual(len(movements), 2)

        balances = {
            row.product_id: row.quantity
            for row in StockBalance.objects.using('inventory').filter(
                warehouse=self.warehouse
            )
        }
        self.assertEqual(balances[self.product_1.id], Decimal('7.000'))
        self.assertEqual(balances[self.product_2.id], Decimal('4.000'))

    def test_stock_in_many_is_idempotent(self):
        from .services import stock_in_many

        items = [
            {'product_id': self.product_1.id, 'quantity': '7.000'},
            {'product_id': self.product_2.id, 'quantity': '4.000'},
        ]
        first = stock_in_many(
            company_id=1, warehouse_id=self.warehouse.id,
            items=items, idempotency_key='TEST-STOCK-IN-MANY-002',
        )
        second = stock_in_many(
            company_id=1, warehouse_id=self.warehouse.id,
            items=items, idempotency_key='TEST-STOCK-IN-MANY-002',
        )

        self.assertTrue(first[2])
        self.assertFalse(second[2])
        self.assertEqual(first[0].pk, second[0].pk)
        self.assertEqual(len(second[1]), 2)
        self.assertEqual(
            StockMovement.objects.using('inventory').count(), 2
        )
        balance = StockBalance.objects.using('inventory').get(
            warehouse=self.warehouse, product_id=self.product_1.id
        )
        self.assertEqual(balance.quantity, Decimal('7.000'))

    def test_stock_in_many_rejects_idempotency_key_reuse_with_different_data(self):
        from .services import stock_in_many

        stock_in_many(
            company_id=1, warehouse_id=self.warehouse.id,
            items=[{'product_id': self.product_1.id, 'quantity': '7.000'}],
            idempotency_key='TEST-STOCK-IN-MANY-003',
        )
        with self.assertRaises(ValidationError):
            stock_in_many(
                company_id=1, warehouse_id=self.warehouse.id,
                items=[{'product_id': self.product_1.id, 'quantity': '8.000'}],
                idempotency_key='TEST-STOCK-IN-MANY-003',
            )

        balance = StockBalance.objects.using('inventory').get(
            warehouse=self.warehouse, product_id=self.product_1.id
        )
        self.assertEqual(balance.quantity, Decimal('7.000'))
        self.assertEqual(StockMovement.objects.using('inventory').count(), 1)

    def test_stock_in_many_can_restore_stock_for_inactive_owned_product(self):
        from .services import stock_in_many

        Product.objects.using("catalog").filter(
            pk=self.product_1.id
        ).update(is_active=False)

        with self.assertRaises(ValidationError):
            stock_in_many(
                company_id=1,
                warehouse_id=self.warehouse.id,
                items=[{"product_id": self.product_1.id, "quantity": "2.000"}],
                idempotency_key="TEST-INACTIVE-STOCK-IN-REJECT",
            )

        operation, movements, created = stock_in_many(
            company_id=1,
            warehouse_id=self.warehouse.id,
            items=[{"product_id": self.product_1.id, "quantity": "2.000"}],
            idempotency_key="TEST-INACTIVE-STOCK-IN-RESTORE",
            allow_inactive_products=True,
        )

        self.assertTrue(created)
        self.assertEqual(len(movements), 1)
        balance = StockBalance.objects.using("inventory").get(
            warehouse=self.warehouse, product_id=self.product_1.id
        )
        self.assertEqual(balance.quantity, Decimal("2.000"))

    def test_stock_in_many_still_rejects_inactive_product_from_another_company(self):
        from .services import stock_in_many

        other_category = Category.objects.using("catalog").create(
            company_id=2, name="Inactive Other Company Category"
        )
        other_product = Product.objects.using("catalog").create(
            company_id=2,
            category=other_category,
            name="Inactive Other Company Product",
            sku="INACTIVE-OTHER-001",
            purchase_price=Decimal("1.00"),
            selling_price=Decimal("2.00"),
            is_active=False,
        )

        with self.assertRaises(ValidationError):
            stock_in_many(
                company_id=1,
                warehouse_id=self.warehouse.id,
                items=[{"product_id": other_product.id, "quantity": "2.000"}],
                idempotency_key="TEST-INACTIVE-CROSS-COMPANY",
                allow_inactive_products=True,
            )

    def test_stock_in_many_rejects_duplicate_products(self):
        from .services import stock_in_many

        with self.assertRaises(ValidationError):
            stock_in_many(
                company_id=1, warehouse_id=self.warehouse.id,
                items=[
                    {'product_id': self.product_1.id, 'quantity': '2.000'},
                    {'product_id': self.product_1.id, 'quantity': '3.000'},
                ],
                idempotency_key='TEST-STOCK-IN-MANY-004',
            )
        self.assertEqual(
            StockMovement.objects.using('inventory').count(), 0
        )


from types import SimpleNamespace
from unittest.mock import patch


class InventoryTenantIsolationAPITests(CatalogProductFixtureMixin, APITestCase):
    databases = {"default", "inventory", "catalog"}

    def setUp(self):
        self.create_catalog_products()
        self.user = SimpleNamespace(
            id=201,
            pk=201,
            company_id=1,
            is_authenticated=True,
        )
        self.client.force_authenticate(user=self.user)
        permission_patcher = patch(
            "accounts.permissions.HasRolePermission.has_permission",
            return_value=True,
        )
        permission_patcher.start()
        self.addCleanup(permission_patcher.stop)

        self.own_warehouse = Warehouse.objects.using("inventory").create(
            company_id=1,
            name="Company One Warehouse",
        )
        self.other_warehouse = Warehouse.objects.using("inventory").create(
            company_id=2,
            name="Company Two Warehouse",
        )

    def test_warehouse_list_only_returns_current_company_warehouses(self):
        response = self.client.get("/api/inventory/warehouses/")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            [item["id"] for item in response.data],
            [self.own_warehouse.id],
        )

    def test_other_company_warehouse_detail_is_hidden(self):
        response = self.client.get(
            f"/api/inventory/warehouses/{self.other_warehouse.id}/"
        )

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_other_company_warehouse_cannot_be_updated_or_deleted(self):
        patch_response = self.client.patch(
            f"/api/inventory/warehouses/{self.other_warehouse.id}/",
            {"name": "Tampered Warehouse"},
            format="json",
        )
        delete_response = self.client.delete(
            f"/api/inventory/warehouses/{self.other_warehouse.id}/"
        )

        self.assertEqual(
            patch_response.status_code,
            status.HTTP_404_NOT_FOUND,
        )
        self.assertEqual(
            delete_response.status_code,
            status.HTTP_404_NOT_FOUND,
        )
        self.other_warehouse.refresh_from_db(using="inventory")
        self.assertEqual(
            self.other_warehouse.name,
            "Company Two Warehouse",
        )
        self.assertTrue(self.other_warehouse.is_active)

    def test_stock_in_cannot_target_another_company_warehouse(self):
        response = self.client.post(
            "/api/inventory/stock-in/",
            {
                "warehouse_id": self.other_warehouse.id,
                "product_id": self.product_1.id,
                "quantity": "3.000",
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(
            StockMovement.objects.using("inventory").count(),
            0,
        )
        self.assertFalse(
            StockBalance.objects.using("inventory").filter(
                warehouse=self.other_warehouse,
                product_id=self.product_1.id,
            ).exists()
        )



# =====================================================
# WAREHOUSE DEFAULT SELECTION API REGRESSION TESTS
# =====================================================

class WarehouseDefaultSelectionAPITests(APITestCase):
    databases = {"default", "inventory"}

    def setUp(self):
        from types import SimpleNamespace
        from unittest.mock import patch

        self.user = SimpleNamespace(
            id=1,
            pk=1,
            company_id=1,
            is_authenticated=True,
        )
        self.client.force_authenticate(user=self.user)
        permission_patcher = patch(
            "accounts.permissions.HasRolePermission.has_permission",
            return_value=True,
        )
        permission_patcher.start()
        self.addCleanup(permission_patcher.stop)

    def test_company_cannot_create_a_second_active_default_warehouse(self):
        Warehouse.objects.using("inventory").create(
            company_id=1,
            name="Main Warehouse",
            is_default=True,
            is_active=True,
        )

        response = self.client.post(
            "/api/inventory/warehouses/",
            {
                "name": "Second Default",
                "is_default": True,
                "is_active": True,
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(
            Warehouse.objects.using("inventory").filter(
                company_id=1,
                is_default=True,
                is_active=True,
            ).count(),
            1,
        )

    def test_company_cannot_promote_another_active_warehouse_to_default(self):
        Warehouse.objects.using("inventory").create(
            company_id=1,
            name="Main Warehouse",
            is_default=True,
            is_active=True,
        )
        secondary = Warehouse.objects.using("inventory").create(
            company_id=1,
            name="Secondary Warehouse",
            is_default=False,
            is_active=True,
        )

        response = self.client.patch(
            f"/api/inventory/warehouses/{secondary.pk}/",
            {"is_default": True},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        secondary.refresh_from_db(using="inventory")
        self.assertFalse(secondary.is_default)

    def test_different_companies_can_each_have_an_active_default(self):
        first = Warehouse.objects.using("inventory").create(
            company_id=1,
            name="Company One Warehouse",
            is_default=True,
            is_active=True,
        )
        second = Warehouse.objects.using("inventory").create(
            company_id=2,
            name="Company Two Warehouse",
            is_default=True,
            is_active=True,
        )

        self.assertNotEqual(first.company_id, second.company_id)


class InventoryListFilterTests(APITestCase):
    databases = {"inventory"}

    def setUp(self):
        from types import SimpleNamespace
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
        self.warehouse = Warehouse.objects.using("inventory").create(
            company_id=1, name="Filter Warehouse", is_default=True
        )

    def test_stock_balance_rejects_invalid_numeric_filter(self):
        response = self.client.get(
            "/api/inventory/stock-balances/?product_id=not-a-number"
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("product_id", response.data)

    def test_stock_movement_rejects_invalid_date_filter(self):
        response = self.client.get(
            "/api/inventory/stock-movements/?date_from=not-a-date"
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("date_from", response.data)

    def test_stock_movement_rejects_reversed_date_range(self):
        response = self.client.get(
            "/api/inventory/stock-movements/?date_from=2026-12-02&date_to=2026-12-01"
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("date_to", response.data)



# =====================================================
# WAREHOUSE STOCK TRANSFER SERVICE TESTS
# =====================================================

class StockTransferServiceTests(CatalogProductFixtureMixin, TestCase):
    databases = {"inventory", "catalog"}

    def setUp(self):
        from .services import transfer_stock
        self.transfer_stock = transfer_stock
        self.create_catalog_products()
        self.source = Warehouse.objects.using("inventory").create(
            company_id=1, name="Transfer Source", is_default=True
        )
        self.destination = Warehouse.objects.using("inventory").create(
            company_id=1, name="Transfer Destination"
        )
        self.balance = StockBalance.objects.using("inventory").create(
            company_id=1,
            warehouse=self.source,
            product_id=self.product_1.id,
            quantity=Decimal("25.000"),
        )

    def test_transfer_moves_stock_and_creates_paired_movements(self):
        transfer, created = self.transfer_stock(
            company_id=1,
            source_warehouse_id=self.source.id,
            destination_warehouse_id=self.destination.id,
            items=[{"product_id": self.product_1.id, "quantity": "7.500"}],
            idempotency_key="transfer-001",
            reference="Internal replenishment",
        )
        self.assertTrue(created)
        self.balance.refresh_from_db(using="inventory")
        destination_balance = StockBalance.objects.using("inventory").get(
            warehouse=self.destination, product_id=self.product_1.id
        )
        self.assertEqual(self.balance.quantity, Decimal("17.500"))
        self.assertEqual(destination_balance.quantity, Decimal("7.500"))
        self.assertEqual(transfer.items.count(), 1)
        movements = StockMovement.objects.using("inventory").filter(
            reference__startswith=f"TRANSFER-{transfer.id}-"
        )
        self.assertEqual(movements.count(), 2)
        self.assertEqual(
            set(movements.values_list("movement_type", flat=True)),
            {"IN", "OUT"},
        )

    def test_transfer_retry_is_idempotent_and_does_not_move_stock_twice(self):
        kwargs = dict(
            company_id=1,
            source_warehouse_id=self.source.id,
            destination_warehouse_id=self.destination.id,
            items=[{"product_id": self.product_1.id, "quantity": "5.000"}],
            idempotency_key="transfer-retry",
        )
        first, created_first = self.transfer_stock(**kwargs)
        second, created_second = self.transfer_stock(**kwargs)
        self.assertTrue(created_first)
        self.assertFalse(created_second)
        self.assertEqual(first.pk, second.pk)
        self.balance.refresh_from_db(using="inventory")
        self.assertEqual(self.balance.quantity, Decimal("20.000"))
        self.assertEqual(StockMovement.objects.using("inventory").count(), 2)

    def test_transfer_rejects_reusing_key_with_different_payload(self):
        kwargs = dict(
            company_id=1,
            source_warehouse_id=self.source.id,
            destination_warehouse_id=self.destination.id,
            idempotency_key="transfer-conflict",
        )
        self.transfer_stock(
            **kwargs,
            items=[{"product_id": self.product_1.id, "quantity": "5.000"}],
        )
        with self.assertRaises(ValidationError):
            self.transfer_stock(
                **kwargs,
                items=[{"product_id": self.product_1.id, "quantity": "6.000"}],
            )
        self.balance.refresh_from_db(using="inventory")
        self.assertEqual(self.balance.quantity, Decimal("20.000"))
        self.assertEqual(StockMovement.objects.using("inventory").count(), 2)

    def test_insufficient_stock_rolls_back_transfer_completely(self):
        with self.assertRaises(ValidationError):
            self.transfer_stock(
                company_id=1,
                source_warehouse_id=self.source.id,
                destination_warehouse_id=self.destination.id,
                items=[{"product_id": self.product_1.id, "quantity": "30.000"}],
                idempotency_key="transfer-insufficient",
            )
        self.balance.refresh_from_db(using="inventory")
        self.assertEqual(self.balance.quantity, Decimal("25.000"))
        self.assertFalse(
            StockTransfer.objects.using("inventory").filter(
                idempotency_key="transfer-insufficient"
            ).exists()
        )
        self.assertEqual(StockMovement.objects.using("inventory").count(), 0)

    def test_transfer_rejects_warehouse_from_another_company(self):
        foreign = Warehouse.objects.using("inventory").create(
            company_id=2, name="Foreign Warehouse"
        )
        with self.assertRaises(ValidationError):
            self.transfer_stock(
                company_id=1,
                source_warehouse_id=self.source.id,
                destination_warehouse_id=foreign.id,
                items=[{"product_id": self.product_1.id, "quantity": "1.000"}],
                idempotency_key="transfer-foreign",
            )
        self.assertEqual(StockMovement.objects.using("inventory").count(), 0)


class StockCountServiceTests(CatalogProductFixtureMixin, TestCase):
    databases = {"inventory", "catalog"}

    def setUp(self):
        self.create_catalog_products()
        self.warehouse = Warehouse.objects.using("inventory").create(company_id=1, name="Count Warehouse")
        self.balance = StockBalance.objects.using("inventory").create(
            company_id=1, warehouse=self.warehouse, product_id=self.product_1.id,
            quantity=Decimal("10.000"), minimum_stock=Decimal("5.000"),
        )

    def test_count_posts_positive_variance_and_audit_snapshot(self):
        count, created = complete_stock_count(
            company_id=1, warehouse_id=self.warehouse.id,
            items=[{"product_id": self.product_1.id, "counted_quantity": "13.000"}],
            idempotency_key="count-positive",
        )
        self.assertTrue(created)
        self.balance.refresh_from_db(using="inventory")
        self.assertEqual(self.balance.quantity, Decimal("13.000"))
        item = count.items.get(product_id=self.product_1.id)
        self.assertEqual(item.system_quantity, Decimal("10.000"))
        self.assertEqual(item.variance, Decimal("3.000"))
        self.assertEqual(StockMovement.objects.using("inventory").get().movement_type, "ADJUSTMENT")

    def test_count_posts_negative_variance_and_allows_zero(self):
        complete_stock_count(
            company_id=1, warehouse_id=self.warehouse.id,
            items=[{"product_id": self.product_1.id, "counted_quantity": "0.000"}],
            idempotency_key="count-zero",
        )
        self.balance.refresh_from_db(using="inventory")
        self.assertEqual(self.balance.quantity, Decimal("0.000"))
        self.assertEqual(StockMovement.objects.using("inventory").get().quantity_after, Decimal("0.000"))

    def test_count_retry_is_idempotent_and_payload_conflict_is_rejected(self):
        kwargs = dict(
            company_id=1, warehouse_id=self.warehouse.id,
            items=[{"product_id": self.product_1.id, "counted_quantity": "12.000"}],
            idempotency_key="count-retry",
        )
        first, created = complete_stock_count(**kwargs)
        second, replay_created = complete_stock_count(**kwargs)
        self.assertTrue(created)
        self.assertFalse(replay_created)
        self.assertEqual(first.pk, second.pk)
        with self.assertRaises(ValidationError):
            complete_stock_count(**{**kwargs, "items": [{"product_id": self.product_1.id, "counted_quantity": "15.000"}]})
        self.balance.refresh_from_db(using="inventory")
        self.assertEqual(self.balance.quantity, Decimal("12.000"))
        self.assertEqual(StockCount.objects.using("inventory").count(), 1)

    def test_count_rejects_foreign_company_warehouse(self):
        foreign = Warehouse.objects.using("inventory").create(company_id=2, name="Foreign")
        with self.assertRaises(ValidationError):
            complete_stock_count(
                company_id=1, warehouse_id=foreign.id,
                items=[{"product_id": self.product_1.id, "counted_quantity": "1.000"}],
                idempotency_key="count-foreign",
            )


class InventoryNestedTenantIsolationAPITests(CatalogProductFixtureMixin, APITestCase):
    databases = {"default", "inventory", "catalog"}

    def setUp(self):
        from types import SimpleNamespace
        from unittest.mock import patch

        self.create_catalog_products()
        self.user = SimpleNamespace(
            id=301, pk=301, company_id=1, is_authenticated=True
        )
        self.client.force_authenticate(user=self.user)
        permission_patcher = patch(
            "accounts.permissions.HasRolePermission.has_permission",
            return_value=True,
        )
        permission_patcher.start()
        self.addCleanup(permission_patcher.stop)

        self.own_source = Warehouse.objects.using("inventory").create(
            company_id=1, name="Tenant One Source", is_default=True
        )
        self.own_destination = Warehouse.objects.using("inventory").create(
            company_id=1, name="Tenant One Destination"
        )
        self.foreign_warehouse = Warehouse.objects.using("inventory").create(
            company_id=2, name="Tenant Two Warehouse"
        )
        self.own_balance = StockBalance.objects.using("inventory").create(
            company_id=1, warehouse=self.own_source,
            product_id=self.product_1.pk, quantity=Decimal("20.000"),
            minimum_stock=Decimal("5.000"),
        )
        self.foreign_balance = StockBalance.objects.using("inventory").create(
            company_id=2, warehouse=self.foreign_warehouse,
            product_id=98765, quantity=Decimal("90.000"),
            minimum_stock=Decimal("2.000"),
        )
        self.own_movement = StockMovement.objects.using("inventory").create(
            company_id=1, warehouse=self.own_source, product_id=self.product_1.pk,
            movement_type="IN", quantity=Decimal("2.000"),
            quantity_before=Decimal("18.000"), quantity_after=Decimal("20.000"),
        )
        self.foreign_movement = StockMovement.objects.using("inventory").create(
            company_id=2, warehouse=self.foreign_warehouse, product_id=98765,
            movement_type="IN", quantity=Decimal("90.000"),
            quantity_before=Decimal("0.000"), quantity_after=Decimal("90.000"),
        )

        from .models import StockTransfer, StockCount
        self.own_transfer = StockTransfer.objects.using("inventory").create(
            company_id=1, source_warehouse=self.own_source,
            destination_warehouse=self.own_destination,
            idempotency_key="tenant-one-transfer", request_hash="a" * 64,
        )
        self.foreign_transfer = StockTransfer.objects.using("inventory").create(
            company_id=2, source_warehouse=self.foreign_warehouse,
            destination_warehouse=Warehouse.objects.using("inventory").create(
                company_id=2, name="Tenant Two Destination"
            ),
            idempotency_key="tenant-two-transfer", request_hash="b" * 64,
        )
        self.own_count = StockCount.objects.using("inventory").create(
            company_id=1, warehouse=self.own_source,
            idempotency_key="tenant-one-count", request_hash="c" * 64,
        )
        self.foreign_count = StockCount.objects.using("inventory").create(
            company_id=2, warehouse=self.foreign_warehouse,
            idempotency_key="tenant-two-count", request_hash="d" * 64,
        )

    def test_stock_balance_and_movement_lists_exclude_foreign_company_rows(self):
        balances = self.client.get("/api/inventory/stock-balances/")
        movements = self.client.get("/api/inventory/stock-movements/")

        self.assertEqual(balances.status_code, status.HTTP_200_OK)
        self.assertEqual(movements.status_code, status.HTTP_200_OK)
        self.assertEqual([row["id"] for row in balances.data], [self.own_balance.pk])
        self.assertEqual([row["id"] for row in movements.data], [self.own_movement.pk])

    def test_transfer_and_stock_count_lists_exclude_foreign_company_rows(self):
        transfers = self.client.get("/api/inventory/transfers/")
        counts = self.client.get("/api/inventory/stock-counts/")

        self.assertEqual(transfers.status_code, status.HTTP_200_OK)
        self.assertEqual(counts.status_code, status.HTTP_200_OK)
        self.assertEqual(
            [row["id"] for row in transfers.data],
            [self.own_transfer.pk],
        )
        self.assertEqual(
            [row["id"] for row in counts.data],
            [self.own_count.pk],
        )

    def test_transfer_action_cannot_use_foreign_company_warehouse(self):
        response = self.client.post(
            "/api/inventory/transfers/",
            {
                "source_warehouse_id": self.own_source.pk,
                "destination_warehouse_id": self.foreign_warehouse.pk,
                "idempotency_key": "cross-tenant-transfer-api",
                "items": [{"product_id": self.product_1.pk, "quantity": "1.000"}],
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(
            StockTransfer.objects.using("inventory").filter(
                idempotency_key="cross-tenant-transfer-api"
            ).exists()
        )

    def test_stock_count_action_cannot_use_foreign_company_warehouse(self):
        response = self.client.post(
            "/api/inventory/stock-counts/",
            {
                "warehouse_id": self.foreign_warehouse.pk,
                "idempotency_key": "cross-tenant-count-api",
                "items": [{"product_id": self.product_1.pk, "counted_quantity": "1.000"}],
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(
            StockCount.objects.using("inventory").filter(
                idempotency_key="cross-tenant-count-api"
            ).exists()
        )
