from rest_framework.permissions import AllowAny
from django.db import IntegrityError, transaction
from decimal import Decimal
from datetime import date
from django.utils import timezone
from rest_framework.views import APIView
from rest_framework.exceptions import NotFound
from django.utils.dateparse import parse_date
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import generics, filters, status
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema, extend_schema_view

from stockflow_common.permissions import RolePermissionRequiredMixin
from eventing.models import enqueue_event, SagaExecution
from .sagas import start_sales_order_saga, execute_sales_order_saga
from .integrations import catalog_product, crm_customer, inventory_stock_operation
from .models import SalesOrder, SalesOrderItem, InvoiceSequence, SalesInvoice, SalesInvoiceItem, InvoicePayment
from .serializers import (
    InvoiceCreateRequestSerializer,
    InvoicePaymentRequestSerializer,
    InvoicePaymentResponseSerializer,
    InvoiceVoidRequestSerializer,
    SalesInvoiceResponseSerializer,
    SalesOrderSerializer,
    SalesOrderTransitionResponseSerializer,
)
from .services import calculate_invoice_tax, tax_breakdown, validate_order_transition


class HealthView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    def get(self, request):
        return Response({"service":"sales-service","status":"ok"})




def _sales_positive_int_filter(query_params, name):
    raw_value = query_params.get(name)
    if raw_value in (None, ""):
        return None
    try:
        value = int(raw_value)
    except (TypeError, ValueError):
        raise ValidationError({name: "A valid integer is required."})
    if value < 1:
        raise ValidationError({name: "Value must be greater than zero."})
    return value


def _sales_date_filter(query_params, name):
    raw_value = query_params.get(name)
    if raw_value in (None, ""):
        return None
    value = parse_date(raw_value)
    if value is None:
        raise ValidationError({name: "Use the YYYY-MM-DD date format."})
    return value


@extend_schema_view(
    get=extend_schema(
        summary="List sales orders",
        parameters=[
            OpenApiParameter("status", OpenApiTypes.STR, enum=[value for value, _ in SalesOrder.Status.choices],
                             description="Only orders in this status."),
            OpenApiParameter("customer_id", OpenApiTypes.INT, description="Only orders for this customer."),
            OpenApiParameter("date_from", OpenApiTypes.DATE, description="Created on or after this date (YYYY-MM-DD)."),
            OpenApiParameter("date_to", OpenApiTypes.DATE, description="Created on or before this date (YYYY-MM-DD)."),
        ],
    ),
    post=extend_schema(summary="Create a draft sales order"),
)
class SalesOrderListCreateAPIView(RolePermissionRequiredMixin, generics.ListCreateAPIView):
    serializer_class = SalesOrderSerializer
    permission_map = {
        "read": "VIEW_SALES",
        "write": "MANAGE_SALES",
    }

    def get_serializer_context(self):
        context = super().get_serializer_context()
        context["company_id"] = self.request.user.company_id
        return context

    filter_backends = [filters.SearchFilter]
    search_fields = ["order_number", "status"]

    def get_queryset(self):
        queryset = SalesOrder.objects.filter(
            company_id=self.request.user.company_id
        ).prefetch_related("items").order_by("-created_at")

        params = self.request.query_params
        status_value = params.get("status")
        if status_value:
            valid_statuses = {choice for choice, _label in SalesOrder.Status.choices}
            if status_value not in valid_statuses:
                raise ValidationError({"status": "Unsupported sales order status."})
            queryset = queryset.filter(status=status_value)

        customer_id = _sales_positive_int_filter(params, "customer_id")
        date_from = _sales_date_filter(params, "date_from")
        date_to = _sales_date_filter(params, "date_to")
        if date_from and date_to and date_from > date_to:
            raise ValidationError({"date_to": "Must be on or after date_from."})
        if customer_id is not None:
            queryset = queryset.filter(customer_id=customer_id)
        if date_from:
            queryset = queryset.filter(created_at__date__gte=date_from)
        if date_to:
            queryset = queryset.filter(created_at__date__lte=date_to)
        return queryset

    def perform_create(self, serializer):
        serializer.save(
            company_id=self.request.user.company_id,
            created_by=self.request.user.id,
        )


@extend_schema_view(
    get=extend_schema(summary="Get a sales order"),
    put=extend_schema(summary="Replace a sales order"),
    patch=extend_schema(summary="Update a sales order"),
    delete=extend_schema(summary="Delete a draft sales order"),
)
class SalesOrderDetailAPIView(RolePermissionRequiredMixin, generics.RetrieveUpdateDestroyAPIView):
    serializer_class = SalesOrderSerializer
    permission_map = {
        "read": "VIEW_SALES",
        "write": "MANAGE_SALES",
    }

    def get_serializer_context(self):
        context = super().get_serializer_context()
        context["company_id"] = self.request.user.company_id
        return context

    def get_queryset(self):
        return SalesOrder.objects.filter(
            company_id=self.request.user.company_id
        ).prefetch_related("items")

    def perform_destroy(self, instance):
        # Re-read and lock the order inside the Sales transaction. The
        # instance passed by DRF may be stale if confirmation started after
        # get_object() but before deletion.
        with transaction.atomic():
            locked = SalesOrder.objects.select_for_update().get(
                pk=instance.pk,
                company_id=self.request.user.company_id,
            )
            if locked.status != SalesOrder.Status.DRAFT:
                raise ValidationError("Only draft orders can be deleted.")
            locked.delete()


class SalesOrderStatusAPIView(RolePermissionRequiredMixin, generics.GenericAPIView):
    """Coordinate sales-order lifecycle changes with inventory as a retryable saga."""

    serializer_class = SalesOrderSerializer
    target_status = None
    permission_map = {"write": "MANAGE_SALES"}

    def get_queryset(self):
        return SalesOrder.objects.filter(
            company_id=self.request.user.company_id
        )

    def post(self, request, *args, **kwargs):
        company_id = request.user.company_id
        with transaction.atomic():
            order = SalesOrder.objects.select_for_update().get(
                pk=self.get_object().pk,
                company_id=company_id,
            )

            if self.target_status == SalesOrder.Status.CONFIRMED:
                if order.status == SalesOrder.Status.DRAFT:
                    order.status = SalesOrder.Status.CONFIRMATION_PENDING
                    order.save(update_fields=["status", "updated_at"])
                    enqueue_event(aggregate_type="SalesOrder",aggregate_id=order.pk,event_type="sales.order.confirmation_pending",payload={"company_id":company_id,"order_id":order.pk,"status":order.status})
                elif order.status != SalesOrder.Status.CONFIRMATION_PENDING:
                    raise ValidationError({
                        "status": f"Cannot confirm an order in {order.status} status."
                    })

            elif self.target_status == SalesOrder.Status.CANCELLED:
                if order.status in {
                    SalesOrder.Status.CONFIRMED,
                    SalesOrder.Status.CANCELLATION_PENDING,
                } and SalesInvoice.objects.filter(
                    company_id=company_id,
                    order_id=order.pk,
                ).exclude(status=SalesInvoice.Status.VOID).exists():
                    raise ValidationError({
                        "invoice": (
                            "This order has an invoice and cannot be cancelled. "
                            "Void or otherwise resolve the invoice first."
                        )
                    })
                if order.status == SalesOrder.Status.DRAFT:
                    order.status = SalesOrder.Status.CANCELLED
                    order.save(update_fields=["status", "updated_at"])
                    enqueue_event(aggregate_type="SalesOrder",aggregate_id=order.pk,event_type="sales.order.cancelled",payload={"company_id":company_id,"order_id":order.pk,"status":order.status})
                    return Response(self.get_serializer(order).data, status=status.HTTP_200_OK)
                if order.status == SalesOrder.Status.CONFIRMATION_PENDING:
                    confirm_key = f"sales-order-{order.pk}-confirm-v1"
                    try:
                        confirmation_operation = inventory_stock_operation(company_id,confirm_key)
                    except DjangoValidationError as exc:
                        raise ValidationError({"inventory":exc.messages})
                    if not confirmation_operation.get("found"):
                        # Confirmation failed before Inventory committed. Since
                        # the order row is locked, no confirmation can still be
                        # posting stock concurrently.
                        order.status = SalesOrder.Status.CANCELLED
                        order.save(update_fields=["status", "updated_at"])
                        enqueue_event(aggregate_type="SalesOrder",aggregate_id=order.pk,event_type="sales.order.cancelled",payload={"company_id":company_id,"order_id":order.pk,"status":order.status})
                        return Response(self.get_serializer(order).data, status=status.HTTP_200_OK)
                    order.status = SalesOrder.Status.CANCELLATION_PENDING
                    order.save(update_fields=["status", "updated_at"])
                    enqueue_event(aggregate_type="SalesOrder",aggregate_id=order.pk,event_type="sales.order.cancellation_pending",payload={"company_id":company_id,"order_id":order.pk,"status":order.status})
                elif order.status == SalesOrder.Status.CONFIRMED:
                    order.status = SalesOrder.Status.CANCELLATION_PENDING
                    order.save(update_fields=["status", "updated_at"])
                    enqueue_event(aggregate_type="SalesOrder",aggregate_id=order.pk,event_type="sales.order.cancellation_pending",payload={"company_id":company_id,"order_id":order.pk,"status":order.status})
                elif order.status != SalesOrder.Status.CANCELLATION_PENDING:
                    raise ValidationError({
                        "status": f"Cannot cancel an order in {order.status} status."
                    })

            if order.status in {
                SalesOrder.Status.CONFIRMATION_PENDING,
                SalesOrder.Status.CANCELLATION_PENDING,
            }:
                action = "CONFIRM" if order.status == SalesOrder.Status.CONFIRMATION_PENDING else "CANCEL"
                saga = start_sales_order_saga(
                    order=order, company_id=company_id, user_id=request.user.id, action=action
                )

        # The saga is committed before the remote Inventory call. If this API
        # process dies or Inventory times out after committing, the durable
        # saga worker resumes using the same Inventory idempotency key.
        saga = execute_sales_order_saga(saga.pk)
        order = SalesOrder.objects.get(pk=order.pk, company_id=company_id)
        response_data = self.get_serializer(order).data
        response_data["saga"] = {
            "id": str(saga.saga_id),
            "status": saga.status,
            "attempts": saga.attempts,
            "retry_at": saga.next_attempt_at,
        }
        response_status = status.HTTP_200_OK if saga.status == SagaExecution.Status.COMPLETED else status.HTTP_202_ACCEPTED
        return Response(response_data, status=response_status)


@extend_schema_view(post=extend_schema(
    summary="Confirm a sales order (reserves stock through a saga)",
    description="200 when the inventory saga completed, 202 while it is still pending or retrying.",
    request=None,
    responses={200: SalesOrderTransitionResponseSerializer, 202: SalesOrderTransitionResponseSerializer},
))
class SalesOrderConfirmAPIView(SalesOrderStatusAPIView):
    target_status = SalesOrder.Status.CONFIRMED


@extend_schema_view(post=extend_schema(
    summary="Cancel a sales order (releases stock through a saga)",
    description="Draft orders are cancelled directly (200, no saga). Otherwise 200 when the inventory saga "
                "completed, 202 while it is still pending or retrying.",
    request=None,
    responses={200: SalesOrderTransitionResponseSerializer, 202: SalesOrderTransitionResponseSerializer},
))
class SalesOrderCancelAPIView(SalesOrderStatusAPIView):
    target_status = SalesOrder.Status.CANCELLED



class SalesInvoiceCreateAPIView(RolePermissionRequiredMixin, APIView):
    """Issue an immutable invoice snapshot from a confirmed sales order."""
    permission_map = {"write": "MANAGE_INVOICES"}

    @extend_schema(
        summary="Issue an invoice for a confirmed sales order",
        description="Idempotent per order: if the order already has an invoice it is returned with 200.",
        request=InvoiceCreateRequestSerializer,
        responses={201: SalesInvoiceResponseSerializer, 200: SalesInvoiceResponseSerializer},
    )
    def post(self, request, pk):
        company_id = request.user.company_id
        due_date_raw = request.data.get("due_date")
        due_date = None
        if due_date_raw:
            due_date = parse_date(str(due_date_raw))
            if due_date is None:
                raise ValidationError({"due_date": "Use YYYY-MM-DD."})
            if due_date < timezone.localdate():
                raise ValidationError({"due_date": "Due date cannot be before the issue date."})
        with transaction.atomic():
            try:
                order = SalesOrder.objects.select_for_update().get(
                    pk=pk, company_id=company_id
                )
            except SalesOrder.DoesNotExist:
                raise NotFound("Sales order not found.")
            existing = SalesInvoice.objects.filter(
                company_id=company_id, order_id=order.pk
            ).first()
            if existing:
                return Response(self.serialize_invoice(existing), status=status.HTTP_200_OK)
            if order.status != SalesOrder.Status.CONFIRMED:
                raise ValidationError({"status": "Only confirmed sales orders can be invoiced."})

            try:
                customer = crm_customer(order.customer_id,company_id,request.auth.get("token"))
            except DjangoValidationError as exc:
                raise ValidationError({"customer":exc.messages})

            sequence, _ = InvoiceSequence.objects.get_or_create(
                company_id=company_id, defaults={"last_number": 0}
            )
            sequence = InvoiceSequence.objects.select_for_update().get(pk=sequence.pk)
            sequence.last_number += 1
            sequence.save(update_fields=["last_number"])
            invoice_number = f"INV-{timezone.localdate():%Y}-{sequence.last_number:06d}"

            order_items = list(SalesOrderItem.objects.filter(order_id=order.pk))
            products={}
            missing=[]
            for line in order_items:
                try:
                    products[line.product_id]=catalog_product(line.product_id,company_id,request.auth.get("token"))
                except DjangoValidationError:
                    missing.append(line.product_id)
            if missing:
                raise ValidationError({"products":f"Products missing from company catalogue: {missing}"})

            # VAT (TVA) per line from the catalogue rate, on the amount after discount.
            rates = [Decimal(str(products[line.product_id].get("tax_rate") or "0")) for line in order_items]
            try:
                tax_amounts, tax_total = calculate_invoice_tax(
                    [(line.subtotal, rate) for line, rate in zip(order_items, rates)], order.discount)
            except ValueError as exc:
                raise ValidationError({"tax_rate": str(exc)})

            invoice = SalesInvoice.objects.create(
                company_id=company_id,
                order=order,
                customer_id=customer.get('id',order.customer_id),
                invoice_number=invoice_number,
                status=SalesInvoice.Status.ISSUED,
                currency="MAD",
                customer_name=customer.get('name',''),
                customer_email=customer.get('email',''),
                issue_date=timezone.localdate(),
                due_date=due_date,
                subtotal=order.subtotal,
                discount=order.discount,
                tax_total=tax_total,
                total=order.total + tax_total,
                amount_paid=Decimal("0.00"),
                notes=order.notes,
                issued_at=timezone.now(),
                created_by=request.user.id,
            )
            SalesInvoiceItem.objects.bulk_create([
                SalesInvoiceItem(
                    invoice=invoice,
                    product_id=line.product_id,
                    product_name=products[line.product_id].get('name',''),
                    sku=products[line.product_id].get('sku',''),
                    quantity=line.quantity,
                    unit_price=line.unit_price,
                    subtotal=line.subtotal,
                    tax_rate=rate,
                    tax_amount=tax_amount,
                )
                for line, rate, tax_amount in zip(order_items, rates, tax_amounts)
            ])
            enqueue_event(
                aggregate_type="SalesInvoice", aggregate_id=invoice.pk,
                event_type="sales.invoice.issued",
                payload={
                    "company_id": company_id, "invoice_id": invoice.pk,
                    "order_id": order.pk, "invoice_number": invoice.invoice_number,
                    "issue_date": invoice.issue_date.isoformat(),
                    "currency": invoice.currency, "subtotal": str(invoice.subtotal),
                    "discount": str(invoice.discount), "tax_total": str(invoice.tax_total),
                    "total": str(invoice.total), "amount_paid": str(invoice.amount_paid),
                    "items": [
                        {"product_id": line.product_id,
                         "product_name": products[line.product_id].get("name", ""),
                         "sku": products[line.product_id].get("sku", ""),
                         "quantity": str(line.quantity), "subtotal": str(line.subtotal),
                         "tax_rate": str(rate), "tax_amount": str(tax_amount)}
                        for line, rate, tax_amount in zip(order_items, rates, tax_amounts)
                    ],
                },
            )
        invoice = SalesInvoice.objects.prefetch_related("items").get(pk=invoice.pk)
        return Response(self.serialize_invoice(invoice), status=status.HTTP_201_CREATED)

    @staticmethod
    def serialize_invoice(invoice):
        return {
            "id": invoice.pk,
            "order_id": invoice.order_id,
            "invoice_number": invoice.invoice_number,
            "status": invoice.status,
            "currency": invoice.currency,
            "customer_id": invoice.customer_id,
            "customer_name": invoice.customer_name,
            "customer_email": invoice.customer_email,
            "issue_date": invoice.issue_date,
            "due_date": invoice.due_date,
            "subtotal": invoice.subtotal,
            "discount": invoice.discount,
            "tax_total": invoice.tax_total,
            "total": invoice.total,
            "amount_paid": invoice.amount_paid,
            "outstanding_balance": invoice.total - invoice.amount_paid,
            "items": [
                {
                    "product_id": item.product_id,
                    "product_name": item.product_name,
                    "sku": item.sku,
                    "quantity": item.quantity,
                    "unit_price": item.unit_price,
                    "subtotal": item.subtotal,
                    "tax_rate": item.tax_rate,
                    "tax_amount": item.tax_amount,
                }
                for item in invoice.items.all()
            ],
            "tax_breakdown": tax_breakdown(invoice.items.all()),
        }


class SalesInvoiceListAPIView(RolePermissionRequiredMixin, APIView):
    permission_map = {"read": "VIEW_INVOICES"}

    @extend_schema(
        summary="List invoices (latest 200)",
        parameters=[
            OpenApiParameter("status", OpenApiTypes.STR, enum=[value for value, _ in SalesInvoice.Status.choices],
                             description="Only invoices in this status."),
        ],
        responses={200: SalesInvoiceResponseSerializer(many=True)},
    )
    def get(self, request):
        invoices = SalesInvoice.objects.filter(
            company_id=request.user.company_id
        ).prefetch_related("items").order_by("-created_at")
        status_filter = request.query_params.get("status")
        if status_filter:
            if status_filter not in {value for value, _ in SalesInvoice.Status.choices}:
                raise ValidationError({"status": "Unsupported invoice status."})
            invoices = invoices.filter(status=status_filter)
        return Response([
            SalesInvoiceCreateAPIView.serialize_invoice(invoice)
            for invoice in invoices[:200]
        ])


class SalesInvoiceVoidAPIView(RolePermissionRequiredMixin, APIView):
    """Void an unpaid invoice without deleting its immutable financial snapshot."""
    permission_map = {"write": "VOID_INVOICES"}

    @extend_schema(
        summary="Void an unpaid invoice",
        request=InvoiceVoidRequestSerializer,
        responses={200: SalesInvoiceResponseSerializer},
    )
    def post(self, request, pk):
        reason = str(request.data.get("reason", "")).strip()
        if not reason:
            raise ValidationError({"reason": "A reason is required to void an invoice."})
        if len(reason) > 1000:
            raise ValidationError({"reason": "Reason must be 1000 characters or fewer."})

        company_id = request.user.company_id
        with transaction.atomic():
            try:
                invoice = SalesInvoice.objects.select_for_update().get(
                    pk=pk, company_id=company_id
                )
            except SalesInvoice.DoesNotExist:
                raise NotFound("Invoice not found.")

            if invoice.status == SalesInvoice.Status.VOID:
                return Response(
                    SalesInvoiceCreateAPIView.serialize_invoice(invoice),
                    status=status.HTTP_200_OK,
                )
            if invoice.status != SalesInvoice.Status.ISSUED or invoice.amount_paid != Decimal("0.00"):
                raise ValidationError({
                    "status": (
                        "Only unpaid issued invoices can be voided. "
                        "Invoices with recorded payments require a refund or credit-note workflow."
                    )
                })
            if InvoicePayment.objects.filter(
                company_id=company_id, invoice_id=invoice.pk
            ).exists():
                raise ValidationError({
                    "payments": "An invoice with payment records cannot be voided."
                })

            invoice.status = SalesInvoice.Status.VOID
            invoice.save(update_fields=["status"])
            enqueue_event(aggregate_type="SalesInvoice",aggregate_id=invoice.pk,event_type="sales.invoice.voided",payload={"company_id":company_id,"invoice_id":invoice.pk,"total":str(invoice.total),"currency":invoice.currency})

        # Audit events are emitted through the Sales service's own event stream.

        invoice = SalesInvoice.objects.prefetch_related("items").get(pk=invoice.pk)
        return Response(SalesInvoiceCreateAPIView.serialize_invoice(invoice), status=status.HTTP_200_OK)


class InvoicePaymentCreateAPIView(RolePermissionRequiredMixin, APIView):
    permission_map = {"write": "RECORD_INVOICE_PAYMENTS"}

    @extend_schema(
        summary="Record a payment against an invoice",
        description="Idempotent on idempotency_key: a replay of the same payment returns it with 200.",
        request=InvoicePaymentRequestSerializer,
        responses={201: InvoicePaymentResponseSerializer, 200: InvoicePaymentResponseSerializer},
    )
    def post(self, request, pk):
        try:
            amount = Decimal(str(request.data.get("amount")))
        except Exception:
            raise ValidationError({"amount": "A valid decimal amount is required."})
        if not amount.is_finite() or amount <= 0 or amount.as_tuple().exponent < -2:
            raise ValidationError({"amount": "Amount must be positive with at most two decimal places."})
        method = request.data.get("method")
        if method not in {value for value, _ in InvoicePayment.Method.choices}:
            raise ValidationError({"method": "Unsupported payment method."})
        idempotency_key = str(request.data.get("idempotency_key", "")).strip()
        if not idempotency_key or len(idempotency_key) > 100:
            raise ValidationError({"idempotency_key": "A unique key of 1-100 characters is required."})
        reference = str(request.data.get("reference", ""))[:100]
        received_at_raw = request.data.get("received_at")
        received_at_was_supplied = received_at_raw not in (None, "")
        received_at = timezone.now()
        if received_at_was_supplied:
            try:
                received_at = timezone.datetime.fromisoformat(str(received_at_raw).replace("Z", "+00:00"))
                if timezone.is_naive(received_at):
                    received_at = timezone.make_aware(received_at)
            except (TypeError, ValueError):
                raise ValidationError({"received_at": "Use an ISO-8601 datetime."})

        company_id = request.user.company_id
        with transaction.atomic():
            try:
                invoice = SalesInvoice.objects.select_for_update().get(
                    pk=pk, company_id=company_id
                )
            except SalesInvoice.DoesNotExist:
                raise NotFound("Invoice not found.")
            previous = InvoicePayment.objects.filter(
                company_id=company_id, idempotency_key=idempotency_key
            ).first()
            if previous:
                payload_mismatch = (
                    previous.invoice_id != invoice.pk
                    or previous.amount != amount
                    or previous.method != method
                    or previous.reference != reference
                    or (received_at_was_supplied and previous.received_at != received_at)
                )
                if payload_mismatch:
                    raise ValidationError({"idempotency_key": "This key was already used for another payment."})
                return Response(self.payment_data(previous), status=status.HTTP_200_OK)
            if invoice.status not in (SalesInvoice.Status.ISSUED, SalesInvoice.Status.PARTIALLY_PAID):
                raise ValidationError({"status": "Payments can only be recorded against issued, unpaid invoices."})
            outstanding = invoice.total - invoice.amount_paid
            if amount > outstanding:
                raise ValidationError({"amount": f"Payment exceeds outstanding balance ({outstanding})."})
            try:
                # A request for another invoice can race on the company-wide
                # idempotency key. Isolate the insert in a savepoint, then
                # resolve the winning payment as a replay or payload conflict.
                with transaction.atomic():
                    payment = InvoicePayment.objects.create(
                        company_id=company_id,
                        invoice=invoice,
                        amount=amount,
                        method=method,
                        reference=reference,
                        idempotency_key=idempotency_key,
                        received_at=received_at,
                        recorded_by=request.user.id,
                    )
            except IntegrityError:
                previous = InvoicePayment.objects.filter(
                    company_id=company_id, idempotency_key=idempotency_key
                ).first()
                if previous is None:
                    raise
                payload_mismatch = (
                    previous.invoice_id != invoice.pk
                    or previous.amount != amount
                    or previous.method != method
                    or previous.reference != reference
                    or (received_at_was_supplied and previous.received_at != received_at)
                )
                if payload_mismatch:
                    raise ValidationError({"idempotency_key": "This key was already used for another payment."})
                return Response(self.payment_data(previous), status=status.HTTP_200_OK)
            invoice.amount_paid += amount
            invoice.status = (
                SalesInvoice.Status.PAID
                if invoice.amount_paid == invoice.total
                else SalesInvoice.Status.PARTIALLY_PAID
            )
            invoice.save(update_fields=["amount_paid", "status"])
            enqueue_event(aggregate_type="InvoicePayment",aggregate_id=payment.pk,event_type="sales.invoice.payment_recorded",payload={"company_id":company_id,"invoice_id":invoice.pk,"payment_id":payment.pk,"amount":str(payment.amount),"currency":invoice.currency,"received_at":payment.received_at.isoformat(),"amount_paid":str(invoice.amount_paid),"invoice_total":str(invoice.total),"invoice_status":invoice.status})
        return Response(self.payment_data(payment), status=status.HTTP_201_CREATED)

    @staticmethod
    def payment_data(payment):
        return {
            "id": payment.pk,
            "invoice_id": payment.invoice_id,
            "amount": payment.amount,
            "method": payment.method,
            "reference": payment.reference,
            "idempotency_key": payment.idempotency_key,
            "received_at": payment.received_at,
            "recorded_by": payment.recorded_by,
        }


# --- Alerts (contract: docs/ALERTS_API.md) ----------------------------------------------
from stockflow_common.alerts import (  # noqa: E402
    AlertsResponseSerializer, alert, alerts_response, company_id_param, require_service_token, saga_alerts,
)
from stockflow_common.permissions import HasRequiredPermission  # noqa: E402

OVERDUE_HIGH_AFTER_DAYS = 30


def overdue_invoice_alerts(company_id, today=None):
    today = today or timezone.localdate()
    invoices = SalesInvoice.objects.filter(
        company_id=company_id,
        status__in=[SalesInvoice.Status.ISSUED, SalesInvoice.Status.PARTIALLY_PAID],
        due_date__lt=today,
    ).order_by("due_date")[:500]
    found = []
    for invoice in invoices:
        days = (today - invoice.due_date).days
        found.append(alert(
            f"overdue-invoice-{invoice.pk}",
            "OVERDUE_INVOICE",
            "HIGH" if days > OVERDUE_HIGH_AFTER_DAYS else "MEDIUM",
            invoice.due_date,
            "/payments",
            {
                "invoice_id": invoice.pk,
                "invoice_number": invoice.invoice_number,
                "customer_name": invoice.customer_name,
                "due_date": invoice.due_date.isoformat(),
                "days_overdue": days,
                "outstanding": f"{invoice.total - invoice.amount_paid:.2f}",
                "currency": invoice.currency,
            },
        ))
    return found


def sales_alerts(company_id, include_sagas=True):
    found = overdue_invoice_alerts(company_id)
    if include_sagas:
        found += saga_alerts(company_id, "/sales")
    return found


class SalesAlertsAPIView(APIView):
    """Overdue invoices for VIEW_INVOICES; failed or stuck order sagas only for MANAGE_SALES."""
    permission_classes = [HasRequiredPermission]
    required_permission = "VIEW_INVOICES"

    @extend_schema(summary="Sales alerts for the signed-in company", responses=AlertsResponseSerializer)
    def get(self, request):
        include_sagas = "MANAGE_SALES" in request.user.permissions
        return alerts_response("sales", sales_alerts(request.user.company_id, include_sagas))


class InternalSalesAlertsAPIView(APIView):
    """Same alerts, sagas included, for the e-mail digest (service token, company in the query)."""
    authentication_classes = []
    permission_classes = [AllowAny]

    @extend_schema(exclude=True)
    def get(self, request):
        require_service_token(request)
        return alerts_response("sales", sales_alerts(company_id_param(request)))
