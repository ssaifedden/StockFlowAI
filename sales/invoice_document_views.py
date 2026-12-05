from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.views import APIView

from accounts.models import Company
from crm.models import Customer
from accounts.permissions import RolePermissionRequiredMixin
from .documents import render_invoice_pdf
from .models import SalesInvoice


class SalesInvoicePDFAPIView(RolePermissionRequiredMixin, APIView):
    permission_map = {"read": "VIEW_INVOICES"}

    def get(self, request, pk):
        invoice = (
            SalesInvoice.objects.using("sales")
            .filter(pk=pk, company_id=request.user.company_id)
            .prefetch_related("items")
            .first()
        )
        if invoice is None:
            raise NotFound("Invoice not found.")
        if invoice.status in (SalesInvoice.Status.DRAFT, SalesInvoice.Status.VOID):
            raise ValidationError({"status": "Only issued invoices can be exported."})

        company = (
            Company.objects.using("default")
            .filter(pk=invoice.company_id)
            .first()
        )
        customer = (
            Customer.objects.using("crm")
            .filter(pk=invoice.customer_id, company_id=invoice.company_id)
            .first()
        )
        return render_invoice_pdf(invoice, company=company, customer=customer)
