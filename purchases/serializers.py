from decimal import Decimal, ROUND_HALF_UP

from django.db import transaction

from rest_framework import serializers

from catalog.models import Product
from crm.models import Supplier
from .models import PurchaseOrder, PurchaseOrderItem


class PurchaseOrderItemSerializer(serializers.ModelSerializer):
    class Meta:
        model = PurchaseOrderItem
        fields = ["id", "product_id", "product_name", "sku", "quantity", "received_quantity", "unit_cost", "subtotal", "tax_rate", "tax_amount"]
        read_only_fields = ["id", "product_name", "sku", "received_quantity", "subtotal", "tax_rate", "tax_amount"]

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
        if supplier_id is not None and not Supplier.objects.using("crm").filter(
            pk=supplier_id, company_id=company_id, is_active=True
        ).exists():
            raise serializers.ValidationError({
                "supplier_id": "Supplier not found, inactive, or does not belong to this company."
            })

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
            product_ids = {row["product_id"] for row in items}
            products = Product.objects.using("catalog").filter(
                id__in=product_ids, company_id=company_id, is_active=True
            )
            product_map = {product.id: product for product in products}
            missing = sorted(product_ids - set(product_map))
            if missing:
                raise serializers.ValidationError({
                    "items": "Unavailable products for this company: " + ", ".join(map(str, missing))
                })
            for row in items:
                product = product_map[row["product_id"]]
                row["product_name"] = product.name
                row["sku"] = product.sku
                row["tax_rate"] = product.tax_rate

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
        line_bases = [
            (row["quantity"] * row["unit_cost"]).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )
            for row in items
        ]
        subtotal = sum(line_bases, Decimal("0.00"))
        discount = Decimal(discount).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        if discount < 0 or discount > subtotal:
            raise serializers.ValidationError({
                "discount": "Discount must be between zero and the subtotal."
            })

        remaining_discount = discount
        line_tax = []
        tax_total = Decimal("0.00")
        for index, (row, base) in enumerate(zip(items, line_bases)):
            if index == len(items) - 1:
                allocated_discount = remaining_discount
            elif subtotal:
                allocated_discount = (discount * base / subtotal).quantize(
                    Decimal("0.01"), rounding=ROUND_HALF_UP
                )
                allocated_discount = min(allocated_discount, remaining_discount)
            else:
                allocated_discount = Decimal("0.00")
            remaining_discount -= allocated_discount
            rate = Decimal(str(row.get("tax_rate", "0.00")))
            if not rate.is_finite() or rate < 0 or rate > 100:
                raise serializers.ValidationError({
                    "items": "VAT rate must be between 0 and 100 percent."
                })
            amount = ((base - allocated_discount) * rate / Decimal("100")).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )
            tax_total += amount
            line_tax.append({
                "tax_rate": rate,
                "tax_amount": amount,
            })
        return {
            "subtotal": subtotal,
            "discount": discount,
            "tax_total": tax_total,
            "total": subtotal - discount + tax_total,
            "line_tax": line_tax,
        }

    def create(self, validated_data):
        items = validated_data.pop("items")
        discount = validated_data.pop("discount", Decimal("0.00"))
        totals = self._totals(items, discount)
        line_tax = totals.pop("line_tax")
        for row, tax in zip(items, line_tax):
            row.update(tax)
        # Keep the order header and all order lines in one Purchases transaction.
        # A failed bulk insert must not leave an empty draft order behind.
        with transaction.atomic(using="purchases"):
            order = PurchaseOrder.objects.using("purchases").create(**validated_data, **totals)
            PurchaseOrderItem.objects.using("purchases").bulk_create(
                self._line_instances(order, items)
            )
        return order

    def update(self, instance, validated_data):
        items = validated_data.pop("items", None)
        requested_discount = validated_data.pop("discount", None)
        from django.db import transaction
        with transaction.atomic(using="purchases"):
            order = PurchaseOrder.objects.using("purchases").select_for_update().get(
                pk=instance.pk, company_id=self.context["company_id"]
            )
            if order.status != PurchaseOrder.Status.DRAFT:
                raise serializers.ValidationError("Only draft purchase orders can be modified.")
            if items is None:
                items = list(order.items.using("purchases").values(
                    "product_id", "product_name", "sku", "quantity", "unit_cost", "tax_rate"
                ))
            discount = requested_discount if requested_discount is not None else order.discount
            totals = self._totals(items, discount)
            line_tax = totals.pop("line_tax")
            for row, tax in zip(items, line_tax):
                row.update(tax)
            for key, value in validated_data.items():
                setattr(order, key, value)
            for key, value in totals.items():
                setattr(order, key, value)
            order.save(using="purchases")
            if "items" in self.initial_data:
                order.items.using("purchases").all().delete()
                PurchaseOrderItem.objects.using("purchases").bulk_create(self._line_instances(order, items))
        return order
