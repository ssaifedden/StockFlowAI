from django.urls import path
from .views import (
    DashboardReportAPIView,
    SalesOverviewReportAPIView,
    SalesTrendReportAPIView,
    TopSellingProductsReportAPIView,
    InventorySummaryReportAPIView,
    PurchasesSummaryReportAPIView,
)

urlpatterns = [
    path("dashboard/", DashboardReportAPIView.as_view(), name="reports-dashboard"),
    path("sales/overview/", SalesOverviewReportAPIView.as_view(), name="reports-sales-overview"),
    path("sales/trends/", SalesTrendReportAPIView.as_view(), name="reports-sales-trends"),
    path("sales/top-products/", TopSellingProductsReportAPIView.as_view(), name="reports-sales-top-products"),
    path("inventory/summary/", InventorySummaryReportAPIView.as_view(), name="reports-inventory-summary"),
    path("purchases/summary/", PurchasesSummaryReportAPIView.as_view(), name="reports-purchases-summary"),
]
