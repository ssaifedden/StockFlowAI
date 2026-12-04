from django.urls import path

from .exports import (
    SalesReportExcelExportAPIView,
    InventoryReportExcelExportAPIView,
    PurchasesReportExcelExportAPIView,
)
from .ai_forecasts import StockDemandForecastAPIView, SalesRevenueForecastAPIView
from .views import (
    DashboardReportAPIView,
    SalesOverviewReportAPIView,
    SalesTrendReportAPIView,
    TopSellingProductsReportAPIView,
    InventorySummaryReportAPIView,
    PurchasesSummaryReportAPIView,
)

urlpatterns = [
    path("exports/sales.xlsx", SalesReportExcelExportAPIView.as_view(), name="reports-export-sales"),
    path("exports/inventory.xlsx", InventoryReportExcelExportAPIView.as_view(), name="reports-export-inventory"),
    path("exports/purchases.xlsx", PurchasesReportExcelExportAPIView.as_view(), name="reports-export-purchases"),
    path("dashboard/", DashboardReportAPIView.as_view(), name="reports-dashboard"),
    path("sales/overview/", SalesOverviewReportAPIView.as_view(), name="reports-sales-overview"),
    path("sales/trends/", SalesTrendReportAPIView.as_view(), name="reports-sales-trends"),
    path("sales/top-products/", TopSellingProductsReportAPIView.as_view(), name="reports-sales-top-products"),
    path("inventory/summary/", InventorySummaryReportAPIView.as_view(), name="reports-inventory-summary"),
    path("purchases/summary/", PurchasesSummaryReportAPIView.as_view(), name="reports-purchases-summary"),
    path("ai/stock-demand/", StockDemandForecastAPIView.as_view(), name="reports-ai-stock-demand"),
    path("ai/sales-revenue/", SalesRevenueForecastAPIView.as_view(), name="reports-ai-sales-revenue"),
]
