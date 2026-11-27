
from decimal import Decimal

from django.db import transaction
from rest_framework import serializers

from .models import SalesOrder, SalesOrderItem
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
