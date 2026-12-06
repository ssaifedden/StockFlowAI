from django.urls import path

from .invoice_document_views import SalesInvoicePDFAPIView
from .views import (
    SalesOrderListCreateAPIView,
    SalesOrderDetailAPIView,
    SalesOrderConfirmAPIView,
    SalesOrderCancelAPIView,
    SalesInvoiceCreateAPIView,
    SalesInvoiceListAPIView,
    InvoicePaymentCreateAPIView,
    SalesInvoiceVoidAPIView,
    SalesAlertsAPIView,
    InternalSalesAlertsAPIView,
)

urlpatterns = [
    path('alerts/', SalesAlertsAPIView.as_view(), name='sales-alerts'),
    path('internal/alerts/', InternalSalesAlertsAPIView.as_view(), name='internal-sales-alerts'),
    path('invoices/<int:pk>/pdf/', SalesInvoicePDFAPIView.as_view(), name='sales-invoice-pdf'),
    path('invoices/', SalesInvoiceListAPIView.as_view(), name='sales-invoice-list'),
    path('orders/<int:pk>/invoice/', SalesInvoiceCreateAPIView.as_view(), name='sales-invoice-create'),
    path('invoices/<int:pk>/void/', SalesInvoiceVoidAPIView.as_view(), name='sales-invoice-void'),
    path('invoices/<int:pk>/payments/', InvoicePaymentCreateAPIView.as_view(), name='sales-invoice-payment-create'),
    path(
        'orders/',
        SalesOrderListCreateAPIView.as_view(),
        name='sales-order-list-create'
    ),
    path(
        'orders/<int:pk>/',
        SalesOrderDetailAPIView.as_view(),
        name='sales-order-detail'
    ),
    path(
        'orders/<int:pk>/confirm/',
        SalesOrderConfirmAPIView.as_view(),
        name='sales-order-confirm'
    ),
    path(
        'orders/<int:pk>/cancel/',
        SalesOrderCancelAPIView.as_view(),
        name='sales-order-cancel'
    ),
]
