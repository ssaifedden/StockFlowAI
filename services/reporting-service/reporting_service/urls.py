from django.urls import path

from reporting.exports import (
    InventoryExcelExportView,
    PurchasesExcelExportView,
    SalesExcelExportView,
)
from reporting.internal import InternalEventFactsView
from reporting.views import (
    DashboardView,
    HealthView,
    InventorySummaryView,
    PurchasesSummaryView,
    SalesOverviewView,
    SalesTrendView,
    TopProductsView,
)

urlpatterns = [
    path("health/", HealthView.as_view()),
    path("api/reports/internal/facts/", InternalEventFactsView.as_view()),
    path("api/reports/dashboard/", DashboardView.as_view()),
    path("api/reports/sales/overview/", SalesOverviewView.as_view()),
    path("api/reports/sales/trends/", SalesTrendView.as_view()),
    path("api/reports/sales/top-products/", TopProductsView.as_view()),
    path("api/reports/inventory/summary/", InventorySummaryView.as_view()),
    path("api/reports/purchases/summary/", PurchasesSummaryView.as_view()),
    path("api/reports/exports/sales.xlsx", SalesExcelExportView.as_view()),
    path("api/reports/exports/inventory.xlsx", InventoryExcelExportView.as_view()),
    path("api/reports/exports/purchases.xlsx", PurchasesExcelExportView.as_view()),
]

from stockflow_common.urls import service_urls  # noqa: E402

urlpatterns += service_urls("reports")
