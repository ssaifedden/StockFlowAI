from decimal import Decimal, ROUND_HALF_UP

from django.db import transaction
from rest_framework import serializers
from drf_spectacular.utils import extend_schema_field

from .models import SalesOrder, SalesOrderItem
from .integrations import catalog_product, crm_customer
from .services import calculate_order_totals


class SalesOrderItemSerializer(serializers.ModelSerializer):

    class Meta:
        model = SalesOrderItem

        fields = [
            'id',
            'product_id',
            'quantity',
            'unit_price',
            'subtotal',
        ]

        read_only_fields = [
            'id',
            'subtotal',
        ]

    def validate_quantity(self, value):
        if value <= 0:
            raise serializers.ValidationError(
                "Quantity must be greater than zero."
            )

        return value

    def validate_unit_price(self, value):
        if value < 0:
            raise serializers.ValidationError(
                "Unit price cannot be negative."
            )

        return value


class SalesOrderSerializer(serializers.ModelSerializer):

    items = SalesOrderItemSerializer(many=True, required=False)

    class Meta:
        model = SalesOrder

        fields = [
            'id',
            'company_id',
            'customer_id',
            'order_number',
            'status',
            'subtotal',
            'discount',
            'total',
            'notes',
            'items',
            'created_by',
            'created_at',
            'updated_at',
        ]

        read_only_fields = [
            'id',
            'company_id',
            'status',
            'subtotal',
            'total',
            'created_by',
            'created_at',
            'updated_at',
        ]

    def validate_discount(self, value):
        if value < 0:
            raise serializers.ValidationError(
                "Discount cannot be negative."
            )

        return value

    def validate(self, attrs):
        company_id = self.context.get("company_id")
        if company_id is None:
            request = self.context.get("request")
            company_id = getattr(getattr(request, "user", None), "company_id", None)

        if company_id is None:
            raise serializers.ValidationError(
                {"detail": "Company context is required to validate order references."}
            )

        customer_id = attrs.get(
            "customer_id",
            getattr(self.instance, "customer_id", None)
        )
        request=self.context.get("request")
        token=(request.auth or {}).get("token") if request and isinstance(request.auth,dict) else None
        if customer_id is not None:
            try: crm_customer(customer_id,company_id,token)
            except Exception as exc: raise serializers.ValidationError({"customer_id":str(exc)})

        items = attrs.get("items")
        if self.instance is None and not items:
            raise serializers.ValidationError({
                "items": "At least one order item is required."
            })
        if "items" in attrs and not items:
            raise serializers.ValidationError({
                "items": "An order must contain at least one item."
            })
        if items is not None:
            product_ids = {item["product_id"] for item in items}
            invalid=[]
            for product_id in product_ids:
                try: catalog_product(product_id,company_id,token)
                except Exception: invalid.append(product_id)
            if invalid:
                raise serializers.ValidationError({"items":"These products are unavailable for this company: "+", ".join(map(str,sorted(invalid)))})

        return attrs

    @staticmethod
    def _build_order_items(order, items_data):
        return [
            SalesOrderItem(
                order=order,
                product_id=item['product_id'],
                quantity=item['quantity'],
                unit_price=item['unit_price'],
                subtotal=(item['quantity'] * item['unit_price']).quantize(
                    Decimal('0.01'),
                    rounding=ROUND_HALF_UP
                ),
            )
            for item in items_data
        ]

    def create(self, validated_data):
        items_data = validated_data.pop('items', [])
        discount = validated_data.pop('discount', Decimal('0.00'))

        try:
            totals = calculate_order_totals(items_data, discount)
        except ValueError as exc:
            raise serializers.ValidationError({'discount': str(exc)})

        with transaction.atomic():
            order = SalesOrder.objects.create(
                **validated_data,
                **totals
            )
            SalesOrderItem.objects.bulk_create(
                self._build_order_items(order, items_data)
            )

        return order

    def update(self, instance, validated_data):
        items_data = validated_data.pop('items', None)
        requested_discount = validated_data.pop('discount', None)

        with transaction.atomic():
            # Lock and re-read the order so a concurrent confirmation cannot
            # be bypassed by a stale serializer instance.
            company_id = self.context.get("company_id", instance.company_id)
            order = SalesOrder.objects.select_for_update().get(
                pk=instance.pk,
                company_id=company_id,
            )
            if order.status != SalesOrder.Status.DRAFT:
                raise serializers.ValidationError(
                    "Only draft orders can be modified."
                )

            if items_data is None:
                items_data = list(
                    order.items.values(
                        'product_id', 'quantity', 'unit_price'
                    )
                )

            discount = (
                requested_discount
                if requested_discount is not None
                else order.discount
            )

            try:
                totals = calculate_order_totals(items_data, discount)
            except ValueError as exc:
                raise serializers.ValidationError({'discount': str(exc)})

            for attr, value in validated_data.items():
                setattr(order, attr, value)

            for attr, value in totals.items():
                setattr(order, attr, value)

            order.save()

            if 'items' in self.initial_data:
                order.items.all().delete()
                SalesOrderItem.objects.bulk_create(
                    self._build_order_items(order, items_data)
                )

        return order


# ---------------------------------------------------------------------------
# Schema-only serializers (OpenAPI documentation; not used at runtime).
# ---------------------------------------------------------------------------


def _enum_field(*values, **kwargs):
    """String documented with an inline enum (avoids enum-name collisions)."""
    field_class = extend_schema_field({"type": "string", "enum": list(values)})(
        type("EnumStringField", (serializers.CharField,), {})
    )
    return field_class(**kwargs)


class SagaStatusResponseSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    status = _enum_field("PENDING", "RUNNING", "RETRY", "COMPLETED", "FAILED")
    attempts = serializers.IntegerField()
    retry_at = serializers.DateTimeField(allow_null=True)


class SalesOrderTransitionResponseSerializer(SalesOrderSerializer):
    # Plain string here so SalesOrder's "status" enum stays a single component.
    status = serializers.CharField(
        read_only=True,
        help_text="One of DRAFT, CONFIRMATION_PENDING, CONFIRMED, CANCELLATION_PENDING, CANCELLED.",
    )
    saga = SagaStatusResponseSerializer(
        read_only=True, required=False,
        help_text="Inventory saga state; absent when a draft order is cancelled directly.",
    )

    class Meta(SalesOrderSerializer.Meta):
        fields = SalesOrderSerializer.Meta.fields + ['saga']


class InvoiceCreateRequestSerializer(serializers.Serializer):
    due_date = serializers.DateField(
        required=False, allow_null=True,
        help_text="YYYY-MM-DD; cannot be before today (the issue date).",
    )


class InvoiceItemResponseSerializer(serializers.Serializer):
    product_id = serializers.IntegerField()
    product_name = serializers.CharField()
    sku = serializers.CharField()
    quantity = serializers.DecimalField(max_digits=14, decimal_places=3)
    unit_price = serializers.DecimalField(max_digits=14, decimal_places=2)
    subtotal = serializers.DecimalField(max_digits=14, decimal_places=2)
    tax_rate = serializers.DecimalField(max_digits=5, decimal_places=2)
    tax_amount = serializers.DecimalField(max_digits=14, decimal_places=2)


class TaxBreakdownResponseSerializer(serializers.Serializer):
    rate = serializers.DecimalField(max_digits=5, decimal_places=2)
    base = serializers.DecimalField(max_digits=14, decimal_places=2)
    tax = serializers.DecimalField(max_digits=14, decimal_places=2)


class SalesInvoiceResponseSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    order_id = serializers.IntegerField()
    invoice_number = serializers.CharField()
    status = _enum_field("DRAFT", "ISSUED", "PARTIALLY_PAID", "PAID", "VOID")
    currency = serializers.CharField()
    customer_id = serializers.IntegerField()
    customer_name = serializers.CharField()
    customer_email = serializers.EmailField(allow_blank=True)
    issue_date = serializers.DateField()
    due_date = serializers.DateField(allow_null=True)
    subtotal = serializers.DecimalField(max_digits=14, decimal_places=2)
    discount = serializers.DecimalField(max_digits=14, decimal_places=2)
    tax_total = serializers.DecimalField(max_digits=14, decimal_places=2)
    total = serializers.DecimalField(max_digits=14, decimal_places=2)
    amount_paid = serializers.DecimalField(max_digits=14, decimal_places=2)
    outstanding_balance = serializers.DecimalField(max_digits=14, decimal_places=2)
    items = InvoiceItemResponseSerializer(many=True)
    tax_breakdown = TaxBreakdownResponseSerializer(many=True)


class InvoiceVoidRequestSerializer(serializers.Serializer):
    reason = serializers.CharField(max_length=1000, help_text="Required, 1-1000 characters.")


PAYMENT_METHODS = ("CASH", "BANK_TRANSFER", "CARD", "CHEQUE", "OTHER")


class InvoicePaymentRequestSerializer(serializers.Serializer):
    amount = serializers.DecimalField(
        max_digits=14, decimal_places=2, help_text="Positive, at most two decimal places, not above the outstanding balance."
    )
    method = _enum_field(*PAYMENT_METHODS)
    idempotency_key = serializers.CharField(
        max_length=100, help_text="Company-wide unique key; replaying the same payment returns it with 200."
    )
    reference = serializers.CharField(required=False, allow_blank=True, help_text="Truncated to 100 characters.")
    received_at = serializers.DateTimeField(required=False, allow_null=True, help_text="ISO-8601; defaults to now.")


class InvoicePaymentResponseSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    invoice_id = serializers.IntegerField()
    amount = serializers.DecimalField(max_digits=14, decimal_places=2)
    method = _enum_field(*PAYMENT_METHODS)
    reference = serializers.CharField()
    idempotency_key = serializers.CharField()
    received_at = serializers.DateTimeField()
    recorded_by = serializers.IntegerField(allow_null=True)
