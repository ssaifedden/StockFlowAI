from django.urls import path

from .views import (
    SalesOrderListCreateAPIView,
    SalesOrderDetailAPIView,
    SalesOrderConfirmAPIView,
    SalesOrderCancelAPIView,
)

urlpatterns = [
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
