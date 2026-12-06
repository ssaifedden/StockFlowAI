from types import SimpleNamespace

from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.views import APIView
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiResponse, extend_schema

from stockflow_common.permissions import RolePermissionRequiredMixin
from .documents import render_invoice_pdf
from .integrations import auth_company
from .models import SalesInvoice


class SalesInvoicePDFAPIView(RolePermissionRequiredMixin, APIView):
    permission_map = {"read": "VIEW_INVOICES"}

    @extend_schema(
        summary="Download an issued invoice as PDF",
        responses={(200, "application/pdf"): OpenApiResponse(
            response=OpenApiTypes.BINARY, description="A4 invoice PDF (sent as an attachment)."
        )},
    )
    def get(self, request, pk):
        invoice = (
            SalesInvoice.objects
            .filter(pk=pk, company_id=request.user.company_id)
            .prefetch_related("items")
            .first()
        )
        if invoice is None:
            raise NotFound("Invoice not found.")
        if invoice.status in (SalesInvoice.Status.DRAFT, SalesInvoice.Status.VOID):
            raise ValidationError({"status": "Only issued invoices can be exported."})

        try:
            company = SimpleNamespace(**auth_company(invoice.company_id))
        except DjangoValidationError:
            company = None  # still render; the seller block falls back to settings
        return render_invoice_pdf(invoice, company=company)
