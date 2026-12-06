from decimal import Decimal, ROUND_HALF_UP

from django.db import transaction

from rest_framework import serializers
from drf_spectacular.utils import extend_schema_field

from .integrations import catalog_product, crm_supplier, document_snapshot
from .models import PurchaseOrder, PurchaseOrderItem


def _status_field(*values, **kwargs):
    """Read-only string documented with an inline enum (avoids enum-name collisions)."""
    field_class = extend_schema_field({"type": "string", "enum": list(values)})(
        type("StatusField", (serializers.CharField,), {})
    )
    return field_class(**kwargs)


class PurchaseOrderItemSerializer(serializers.ModelSerializer):
    class Meta:
        model = PurchaseOrderItem
        fields = ["id", "product_id", "product_name", "sku", "quantity", "received_quantity", "unit_cost", "tax_rate", "tax_amount", "subtotal"]
        read_only_fields = ["id", "product_name", "sku", "received_quantity", "tax_rate", "tax_amount", "subtotal"]

    def validate_quantity(self, value):
        if value <= 0:
            raise serializers.ValidationError("Quantity must be greater than zero.")
        return value

    def validate_unit_cost(self, value):
        if value < 0:
            raise serializers.ValidationError("Unit cost cannot be negative.")
        return value


class PurchaseOrderSerializer(serializers.ModelSerializer):
    items = PurchaseOrderItemSerializer(many=True, required=False)

    class Meta:
        model = PurchaseOrder
        fields = [
            "id", "company_id", "supplier_id", "order_number", "status",
            "order_date", "expected_delivery_date", "currency", "subtotal",
            "discount", "tax_total", "total", "notes", "items", "created_by",
            "approved_by", "approved_at", "created_at", "updated_at",
        ]
        read_only_fields = [
            "id", "company_id", "status", "subtotal", "tax_total", "total", "created_by",
            "approved_by", "approved_at", "created_at", "updated_at",
        ]

    def validate_discount(self, value):
        if value < 0:
            raise serializers.ValidationError("Discount cannot be negative.")
        return value

    def validate_currency(self, value):
        value = value.upper()
        if len(value) != 3 or not value.isalpha():
            raise serializers.ValidationError("Use a valid three-letter currency code.")
        return value

    def validate(self, attrs):
        company_id = self.context.get("company_id")
        supplier_id = attrs.get("supplier_id", getattr(self.instance, "supplier_id", None))
        if company_id is None:
            raise serializers.ValidationError({"detail": "Company context is required."})
        if supplier_id is not None:
            try:
                crm_supplier(supplier_id,company_id,self.context.get("token"))
            except Exception:
                raise serializers.ValidationError({"supplier_id":"Supplier not found, inactive, or outside this company."})

        order_date = attrs.get("order_date", getattr(self.instance, "order_date", None))
        expected = attrs.get("expected_delivery_date", getattr(self.instance, "expected_delivery_date", None))
        if order_date and expected and expected < order_date:
            raise serializers.ValidationError({
                "expected_delivery_date": "Expected delivery cannot be before the order date."
            })

        items = attrs.get("items")
        if self.instance is None and not items:
            raise serializers.ValidationError({"items": "At least one purchase item is required."})
        if "items" in attrs and not items:
            raise serializers.ValidationError({"items": "A purchase order must contain at least one item."})
        if items is not None:
            for row in items:
                try:
                    product= catalog_product(row["product_id"],company_id,self.context.get("token"))
                except Exception:
                    raise serializers.ValidationError({"items":f"Product {row['product_id']} is unavailable for this company."})
                row["product_name"]=product.get("name","")
                row["sku"]=product.get("sku","")
                row["tax_rate"]=Decimal(str(product.get("tax_rate", "0.00")) )

        # Validate the document-level discount before persistence so clients
        # receive a normal field validation response rather than a save error.
        if items is not None:
            subtotal = sum(
                (
                    (row["quantity"] * row["unit_cost"]).quantize(
                        Decimal("0.01"), rounding=ROUND_HALF_UP
                    )
                    for row in items
                ),
                Decimal("0.00"),
            )
            discount = attrs.get("discount", getattr(self.instance, "discount", Decimal("0.00")))
            if discount > subtotal:
                raise serializers.ValidationError({
                    "discount": "Discount cannot exceed the subtotal."
                })
        return attrs

    @staticmethod
    def _line_instances(order, items):
        result = []
        for row in items:
            line_total = (row["quantity"] * row["unit_cost"]).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )
            result.append(PurchaseOrderItem(
                order=order,
                product_id=row["product_id"],
                product_name=row["product_name"],
                sku=row.get("sku", ""),
                quantity=row["quantity"],
                unit_cost=row["unit_cost"],
                subtotal=line_total,
                tax_rate=row.get("tax_rate", Decimal("0.00")),
                tax_amount=row.get("tax_amount", Decimal("0.00")),
            ))
        return result

    def _totals(self, items, discount):
        cent = Decimal("0.01")
        line_bases = [
            (row["quantity"] * row["unit_cost"]).quantize(cent, rounding=ROUND_HALF_UP)
            for row in items
        ]
        subtotal = sum(line_bases, Decimal("0.00"))
        if discount > subtotal:
            raise serializers.ValidationError({"discount": "Discount cannot exceed the subtotal."})

        remaining_discount = discount
        tax_total = Decimal("0.00")
        for index, (row, base) in enumerate(zip(items, line_bases)):
            if index == len(items) - 1:
                allocated_discount = remaining_discount
            elif subtotal:
                allocated_discount = (discount * base / subtotal).quantize(
                    cent, rounding=ROUND_HALF_UP
                )
                allocated_discount = min(allocated_discount, remaining_discount)
            else:
                allocated_discount = Decimal("0.00")
            remaining_discount -= allocated_discount
            taxable_base = base - allocated_discount
            rate = Decimal(str(row.get("tax_rate", "0.00")))
            if rate < 0 or rate > 100:
                raise serializers.ValidationError({"items": "Tax rate must be between 0 and 100."})
            tax_amount = (taxable_base * rate / Decimal("100")).quantize(
                cent, rounding=ROUND_HALF_UP
            )
            row["tax_rate"] = rate
            row["tax_amount"] = tax_amount
            tax_total += tax_amount

        return {
            "subtotal": subtotal,
            "discount": discount,
            "tax_total": tax_total,
            "total": subtotal - discount + tax_total,
        }

    def create(self, validated_data):
        items = validated_data.pop("items")
        discount = validated_data.pop("discount", Decimal("0.00"))
        totals = self._totals(items, discount)
        # Keep the order header and all order lines in one Purchases transaction.
        # A failed bulk insert must not leave an empty draft order behind.
        with transaction.atomic():
            order = PurchaseOrder.objects.create(**validated_data, **totals)
            PurchaseOrderItem.objects.bulk_create(
                self._line_instances(order, items)
            )
        return order

    def update(self, instance, validated_data):
        items = validated_data.pop("items", None)
        requested_discount = validated_data.pop("discount", None)
        from django.db import transaction
        with transaction.atomic():
            order = PurchaseOrder.objects.select_for_update().get(
                pk=instance.pk, company_id=self.context["company_id"]
            )
            if order.status != PurchaseOrder.Status.DRAFT:
                raise serializers.ValidationError("Only draft purchase orders can be modified.")
            if items is None:
                items = list(order.items.values(
                    "product_id", "product_name", "sku", "quantity", "unit_cost", "tax_rate"
                ))
            discount = requested_discount if requested_discount is not None else order.discount
            totals = self._totals(items, discount)
            for key, value in validated_data.items():
                setattr(order, key, value)
            for key, value in totals.items():
                setattr(order, key, value)
            order.save()
            if "items" in self.initial_data:
                order.items.all().delete()
                PurchaseOrderItem.objects.bulk_create(self._line_instances(order, items))
        return order


class SupplierInvoiceDraftSerializer(serializers.ModelSerializer):
    # Read-only; declared only so the schema does not emit a second "status" enum
    # that collides with PurchaseOrder's. Output is unchanged (the stored string).
    status = serializers.CharField(read_only=True, help_text="One of DRAFT, REVIEWED, CANCELLED.")

    class Meta:
        from .models import SupplierInvoiceDraft
        model = SupplierInvoiceDraft
        fields = [
            "id", "company_id", "supplier_id", "source_document_id", "purchase_order",
            "invoice_number", "invoice_date", "currency", "total",
            "status", "notes", "created_by", "created_at", "updated_at",
        ]
        read_only_fields = [
            "id", "company_id", "status", "created_by", "created_at", "updated_at",
        ]

    def validate_currency(self, value):
        value = value.upper()
        if len(value) != 3 or not value.isalpha():
            raise serializers.ValidationError("Use a valid three-letter currency code.")
        return value

    def validate_total(self, value):
        if value <= 0:
            raise serializers.ValidationError("Invoice total must be greater than zero.")
        return value

    def validate(self, attrs):
        company_id = self.context.get("company_id")
        if not company_id:
            raise serializers.ValidationError({"detail": "Company context is required."})
        try:
            crm_supplier(attrs["supplier_id"], company_id, self.context.get("token"))
        except Exception:
            raise serializers.ValidationError({
                "supplier_id": "Supplier not found, inactive, or outside this company."
            })
        try:
            source = document_snapshot(attrs["source_document_id"], company_id)
        except Exception:
            raise serializers.ValidationError({
                "source_document_id": "Source document not found or not accessible for this company."
            })
        if source.get("document_type") != "SUPPLIER_INVOICE" or source.get("status") != "VERIFIED":
            raise serializers.ValidationError({
                "source_document_id": "Only a verified supplier invoice can create a draft."
            })
        purchase_order = attrs.get("purchase_order")
        if purchase_order is not None:
            if purchase_order.company_id != company_id:
                raise serializers.ValidationError({"purchase_order": "Purchase order is outside this company."})
            if purchase_order.supplier_id != attrs["supplier_id"]:
                raise serializers.ValidationError({"purchase_order": "Purchase order supplier does not match the invoice supplier."})
            if purchase_order.status not in (
                PurchaseOrder.Status.APPROVED,
                PurchaseOrder.Status.PARTIALLY_RECEIVED,
                PurchaseOrder.Status.RECEIVED,
            ):
                raise serializers.ValidationError({"purchase_order": "Only approved purchase orders can be matched."})
        attrs["invoice_number"] = attrs["invoice_number"].strip()
        if not attrs["invoice_number"]:
            raise serializers.ValidationError({"invoice_number": "Invoice number is required."})
        return attrs

    def create(self, validated_data):
        from .models import SupplierInvoiceDraft
        return SupplierInvoiceDraft.objects.create(**validated_data)

 
class SupplierInvoiceDraftLineSerializer(serializers.ModelSerializer):
    class Meta:
        from .models import SupplierInvoiceDraftLine
        model = SupplierInvoiceDraftLine
        fields = [
            "id", "line_number", "description", "product_id",
            "purchase_order_item_id", "quantity", "unit_price",
            "tax_rate", "tax_amount", "line_total", "created_at",
        ]
        read_only_fields = ["id", "tax_amount", "line_total", "created_at"]

    def validate(self, attrs):
        quantity = attrs["quantity"]
        unit_price = attrs["unit_price"]
        rate = attrs.get("tax_rate", Decimal("0.00"))
        if quantity <= 0 or unit_price < 0 or rate < 0 or rate > 100:
            raise serializers.ValidationError("Quantity, price, or VAT rate is invalid.")
        base = (quantity * unit_price).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        tax = (base * rate / Decimal("100")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        attrs["tax_amount"] = tax
        attrs["line_total"] = base + tax
        return attrs


class ReviewedInvoiceLineSerializer(serializers.Serializer):
    """An invoice line read by OCR and checked by a person."""

    sku = serializers.CharField(max_length=64, required=False, allow_blank=True)
    description = serializers.CharField(max_length=500, required=False, allow_blank=True)
    quantity = serializers.DecimalField(max_digits=14, decimal_places=3, min_value=Decimal("0.001"))
    unit_price = serializers.DecimalField(max_digits=14, decimal_places=2, min_value=Decimal("0"))
    tax_rate = serializers.DecimalField(
        max_digits=5, decimal_places=2, min_value=Decimal("0"), max_value=Decimal("100"), required=False
    )


# ---------------------------------------------------------------------------
# Schema-only serializers (OpenAPI documentation; not used at runtime).
# ---------------------------------------------------------------------------




class DetailResponseSerializer(serializers.Serializer):
    detail = serializers.CharField()


class GoodsReceiptItemResponseSerializer(serializers.Serializer):
    goods_receipt_item_id = serializers.IntegerField()
    purchase_order_item_id = serializers.IntegerField()
    product_id = serializers.IntegerField()
    product_name = serializers.CharField()
    quantity = serializers.DecimalField(max_digits=14, decimal_places=3)


class GoodsReceiptResponseSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    order_id = serializers.IntegerField()
    warehouse_id = serializers.IntegerField()
    status = _status_field("PENDING_APPROVAL", "PENDING_INVENTORY", "COMPLETED")
    idempotency_key = serializers.CharField()
    received_by = serializers.IntegerField(allow_null=True)
    received_at = serializers.DateTimeField()
    items = GoodsReceiptItemResponseSerializer(many=True)


class SupplierReturnItemResponseSerializer(serializers.Serializer):
    goods_receipt_item_id = serializers.IntegerField()
    product_id = serializers.IntegerField()
    product_name = serializers.CharField()
    quantity = serializers.DecimalField(max_digits=14, decimal_places=3)


class SupplierReturnResponseSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    order_id = serializers.IntegerField()
    return_number = serializers.CharField()
    warehouse_id = serializers.IntegerField()
    reason = serializers.CharField()
    status = _status_field("PENDING_APPROVAL", "PENDING_INVENTORY", "COMPLETED", "CANCELLED")
    idempotency_key = serializers.CharField()
    created_by = serializers.IntegerField(allow_null=True)
    approved_by = serializers.IntegerField(allow_null=True)
    approved_at = serializers.DateTimeField(allow_null=True)
    created_at = serializers.DateTimeField()
    items = SupplierReturnItemResponseSerializer(many=True)


class SupplierInvoiceDraftCreateRequestSerializer(SupplierInvoiceDraftSerializer):
    order_reference = serializers.CharField(
        required=False, allow_blank=True,
        help_text="Supplier's purchase order number (e.g. BC-2026-0021); links a matching approved order.",
    )
    lines = ReviewedInvoiceLineSerializer(
        many=True, required=False,
        help_text="Reviewed invoice lines; matched to the linked order's lines by SKU.",
    )

    class Meta(SupplierInvoiceDraftSerializer.Meta):
        fields = SupplierInvoiceDraftSerializer.Meta.fields + ["order_reference", "lines"]


class SupplierInvoiceDraftCreateResponseSerializer(SupplierInvoiceDraftSerializer):
    lines_created = serializers.IntegerField(read_only=True)
    lines_matched_to_order = serializers.IntegerField(read_only=True)

    class Meta(SupplierInvoiceDraftSerializer.Meta):
        fields = SupplierInvoiceDraftSerializer.Meta.fields + ["lines_created", "lines_matched_to_order"]


class InvoiceMatchLineResponseSerializer(serializers.Serializer):
    invoice_line_id = serializers.IntegerField()
    status = _status_field("MATCHED", "VARIANCE", "UNMATCHED")
    reason = serializers.CharField(required=False, help_text="Only present when status is UNMATCHED.")
    purchase_order_item_id = serializers.IntegerField(required=False)
    ordered_quantity = serializers.DecimalField(max_digits=14, decimal_places=3, required=False)
    received_quantity = serializers.DecimalField(max_digits=14, decimal_places=3, required=False)
    invoiced_quantity = serializers.DecimalField(max_digits=14, decimal_places=3, required=False)
    total_invoiced_quantity_for_po_line = serializers.DecimalField(max_digits=14, decimal_places=3, required=False)
    ordered_unit_price = serializers.DecimalField(max_digits=14, decimal_places=2, required=False)
    invoiced_unit_price = serializers.DecimalField(max_digits=14, decimal_places=2, required=False)
    ordered_tax_rate = serializers.DecimalField(max_digits=5, decimal_places=2, required=False)
    invoiced_tax_rate = serializers.DecimalField(max_digits=5, decimal_places=2, required=False)
    quantity_match = serializers.BooleanField(required=False)
    price_match = serializers.BooleanField(required=False)
    tax_match = serializers.BooleanField(required=False)


class InvoiceMatchResponseSerializer(serializers.Serializer):
    draft_id = serializers.IntegerField()
    purchase_order_id = serializers.IntegerField()
    status = _status_field("MATCHED", "VARIANCE")
    header_total = serializers.DecimalField(max_digits=14, decimal_places=2)
    lines_total = serializers.DecimalField(max_digits=14, decimal_places=2)
    header_total_match = serializers.BooleanField()
    lines = InvoiceMatchLineResponseSerializer(many=True)
    approval_allowed = serializers.BooleanField()
    side_effects = serializers.CharField(help_text='Always "none": matching is read-only.')


class SupplierInvoiceDraftApproveResponseSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    status = serializers.CharField(help_text="One of DRAFT, REVIEWED, CANCELLED.")
    side_effects = serializers.CharField(help_text='Always "none": approval posts nothing.')


class SupplierInvoiceDraftApproveConflictResponseSerializer(serializers.Serializer):
    detail = serializers.CharField()
    matching = InvoiceMatchResponseSerializer()


class SupplierInvoiceDraftLinkOrderRequestSerializer(serializers.Serializer):
    purchase_order_id = serializers.IntegerField(
        help_text="Approved, partially received or received order of the same supplier."
    )
