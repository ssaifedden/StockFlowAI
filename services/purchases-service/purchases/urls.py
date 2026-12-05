from django.urls import path
from .views import (
    PurchaseOrderListCreateAPIView,
    PurchaseOrderDetailAPIView,
    PurchaseOrderSubmitAPIView,
    PurchaseOrderApproveAPIView,
    PurchaseOrderCancelAPIView,
    PurchaseOrderReceiveAPIView,
    PurchaseOrderSupplierReturnAPIView,
    SupplierReturnApproveAPIView,
    SupplierReturnCancelAPIView,
    SupplierInvoiceDraftCreateAPIView,
)

urlpatterns = [
    path("supplier-invoice-drafts/", SupplierInvoiceDraftCreateAPIView.as_view(), name="supplier-invoice-draft-list"),
    path("supplier-invoice-drafts/from-document/", SupplierInvoiceDraftCreateAPIView.as_view(), name="supplier-invoice-draft-from-document"),
    path("orders/", PurchaseOrderListCreateAPIView.as_view(), name="purchase-order-list-create"),
    path("orders/<int:pk>/", PurchaseOrderDetailAPIView.as_view(), name="purchase-order-detail"),
    path("orders/<int:pk>/submit/", PurchaseOrderSubmitAPIView.as_view(), name="purchase-order-submit"),
    path("orders/<int:pk>/approve/", PurchaseOrderApproveAPIView.as_view(), name="purchase-order-approve"),
    path("orders/<int:pk>/cancel/", PurchaseOrderCancelAPIView.as_view(), name="purchase-order-cancel"),
    path("orders/<int:pk>/receive/", PurchaseOrderReceiveAPIView.as_view(), name="purchase-order-receive"),
    path("orders/<int:pk>/returns/", PurchaseOrderSupplierReturnAPIView.as_view(), name="purchase-order-supplier-return"),
    path("orders/<int:pk>/returns/<int:return_id>/approve/", SupplierReturnApproveAPIView.as_view(), name="supplier-return-approve"),
    path("orders/<int:pk>/returns/<int:return_id>/cancel/", SupplierReturnCancelAPIView.as_view(), name="supplier-return-cancel"),
]
