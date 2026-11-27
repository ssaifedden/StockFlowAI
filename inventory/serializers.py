from rest_framework import serializers

from .models import Warehouse, StockBalance, StockMovement
from decimal import Decimal


class WarehouseSerializer(serializers.ModelSerializer):

    class Meta:
        model = Warehouse
        validators = []

        fields = [
            'id',
            'company_id',
            'name',
            'address',
            'is_default',
            'is_active',
            'created_at',
            'updated_at',
        ]

        read_only_fields = [
            'id',
            'company_id',
            'created_at',
            'updated_at',
        ]


class StockBalanceSerializer(serializers.ModelSerializer):

    class Meta:
        model = StockBalance

        fields = [
            'id',
            'company_id',
            'warehouse',
            'product_id',
            'quantity',
            'minimum_stock',
            'updated_at',
        ]

        read_only_fields = fields


class StockMovementSerializer(serializers.ModelSerializer):

    class Meta:
        model = StockMovement

        fields = [
            'id',
            'company_id',
            'warehouse',
            'product_id',
            'movement_type',
            'quantity',
            'quantity_before',
            'quantity_after',
            'reference',
            'notes',
            'created_by',
            'created_at',
        ]

        read_only_fields = fields


class StockInSerializer(serializers.Serializer):

    warehouse_id = serializers.IntegerField(min_value=1)
    product_id = serializers.IntegerField(min_value=1)

    quantity = serializers.DecimalField(
        max_digits=14,
        decimal_places=3,
        min_value=Decimal('0.001')
    )

    reference = serializers.CharField(
        max_length=100,
        required=False,
        allow_blank=True
    )

    notes = serializers.CharField(
        required=False,
        allow_blank=True
    )


class StockOutSerializer(serializers.Serializer):

    warehouse_id = serializers.IntegerField(min_value=1)
    product_id = serializers.IntegerField(min_value=1)

    quantity = serializers.DecimalField(
        max_digits=14,
        decimal_places=3,
        min_value=Decimal('0.001')
    )

    reference = serializers.CharField(
        max_length=100,
        required=False,
        allow_blank=True
    )

    notes = serializers.CharField(
        required=False,
        allow_blank=True
    )


class StockAdjustmentSerializer(serializers.Serializer):

    warehouse_id = serializers.IntegerField(min_value=1)
    product_id = serializers.IntegerField(min_value=1)

    new_quantity = serializers.DecimalField(
        max_digits=14,
        decimal_places=3,
        min_value=0
    )

    reference = serializers.CharField(
        max_length=100,
        required=False,
        allow_blank=True
    )

    notes = serializers.CharField(
        required=False,
        allow_blank=True
    )


class StockOutManyItemSerializer(serializers.Serializer):

    product_id = serializers.IntegerField(min_value=1)

    quantity = serializers.DecimalField(
        max_digits=14,
        decimal_places=3,
        min_value=Decimal('0.001')
    )


class StockOutManySerializer(serializers.Serializer):

    warehouse_id = serializers.IntegerField(min_value=1)

    idempotency_key = serializers.CharField(
        max_length=100,
        trim_whitespace=True
    )

    items = StockOutManyItemSerializer(
        many=True,
        allow_empty=False
    )

    reference = serializers.CharField(
        max_length=100,
        required=False,
        allow_blank=True
    )

    notes = serializers.CharField(
        required=False,
        allow_blank=True
    )

    def validate_idempotency_key(self, value):

        if not value.strip():
            raise serializers.ValidationError(
                "Idempotency key cannot be empty."
            )

        return value

    def validate_items(self, items):

        product_ids = [
            item['product_id']
            for item in items
        ]

        if len(product_ids) != len(set(product_ids)):
            raise serializers.ValidationError(
                "Duplicate product IDs are not allowed."
            )

        return items