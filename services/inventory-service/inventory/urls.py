from django.urls import path

from .views import (
    WarehouseListCreateAPIView,
    WarehouseDetailAPIView,
    StockBalanceListAPIView,
    StockMovementListAPIView,
    StockInAPIView,
    StockOutAPIView,
    StockAdjustmentAPIView,
    StockOutManyAPIView,
    StockTransferListCreateAPIView,
    LowStockListAPIView,
    StockCountListCreateAPIView,
    InternalInventoryAPIView,
    InventoryAlertsAPIView,
    InternalInventoryAlertsAPIView,
)


urlpatterns = [
    # Before the generic internal route, which only accepts POST.
    path('internal/alerts/', InternalInventoryAlertsAPIView.as_view(), name='internal-inventory-alerts'),
    path('internal/<str:action>/', InternalInventoryAPIView.as_view(), name='internal-inventory'),
    path('alerts/', InventoryAlertsAPIView.as_view(), name='inventory-alerts'),
    path('low-stock/', LowStockListAPIView.as_view(), name='low-stock-list'),
    path('stock-counts/', StockCountListCreateAPIView.as_view(), name='stock-count-list-create'),
    path('transfers/', StockTransferListCreateAPIView.as_view(), name='stock-transfer-list-create'),
    # Warehouses
    path(
        'warehouses/',
        WarehouseListCreateAPIView.as_view(),
        name='warehouse-list-create'
    ),

    path(
        'warehouses/<int:pk>/',
        WarehouseDetailAPIView.as_view(),
        name='warehouse-detail'
    ),

    # Stock Balances
    path(
        'stock-balances/',
        StockBalanceListAPIView.as_view(),
        name='stock-balance-list'
    ),

    # Stock Movements
    path(
        'stock-movements/',
        StockMovementListAPIView.as_view(),
        name='stock-movement-list'
    ),

    # Stock In
    path(
        'stock-in/',
        StockInAPIView.as_view(),
        name='stock-in'
    ),

    # Stock Out
    path(
        'stock-out/',
        StockOutAPIView.as_view(),
        name='stock-out'
    ),
        # Stock Out Many
    path(
        'stock-out-many/',
        StockOutManyAPIView.as_view(),
        name='stock-out-many'
    ),

    # Stock Adjustment
    path(
        'stock-adjustment/',
        StockAdjustmentAPIView.as_view(),
        name='stock-adjustment'
    ),
]