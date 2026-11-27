
from decimal import Decimal

from django.db import transaction
from rest_framework import serializers

from .models import SalesOrder, SalesOrderItem
from catalog.models import Product
from crm.models import Customer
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

    items = SalesOrderItemSerializer(many=True)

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
        if customer_id is not None and not Customer.objects.using("crm").filter(
            id=customer_id,
            company_id=company_id,
            is_active=True
        ).exists():
            raise serializers.ValidationError({
                "customer_id": "Customer not found, inactive, or does not belong to this company."
            })

        items = attrs.get("items")
        if items is not None:
            product_ids = {item["product_id"] for item in items}
            valid_product_ids = set(
                Product.objects.using("catalog").filter(
                    id__in=product_ids,
                    company_id=company_id,
                    is_active=True
                ).values_list("id", flat=True)
            )
            invalid_product_ids = sorted(product_ids - valid_product_ids)
            if invalid_product_ids:
                raise serializers.ValidationError({
                    "items": (
                        "These products are unavailable for this company: "
                        + ", ".join(str(product_id) for product_id in invalid_product_ids)
                    )
                })

        return attrs

    def create(self, validated_data):

        items_data = validated_data.pop('items')

        discount = validated_data.pop(
            'discount',
            Decimal('0.00')
        )

        try:
            totals = calculate_order_totals(
                items_data,
                discount
            )

        except ValueError as exc:
            raise serializers.ValidationError({
                'discount': str(exc)
            })

        with transaction.atomic(using='sales'):

            order = SalesOrder.objects.using('sales').create(
                **validated_data,
                **totals
            )

            order_items = []

            for item in items_data:

                item_subtotal = (
                    item['quantity'] * item['unit_price']
                )

                order_items.append(
                    SalesOrderItem(
                        order=order,
                        product_id=item['product_id'],
                        quantity=item['quantity'],
                        unit_price=item['unit_price'],
                        subtotal=item_subtotal,
                    )
                )

            SalesOrderItem.objects.using('sales').bulk_create(
                order_items
            )

        return order
