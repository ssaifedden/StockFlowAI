from django.urls import path

from .views import (
    SalesOrderListCreateAPIView,
    SalesOrderDetailAPIView,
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
]