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

    def validate(self, attrs):
        company_id = self.context.get("company_id")
        if company_id is None:
            request = self.context.get("request")
            company_id = getattr(getattr(request, "user", None), "company_id", None)
        if company_id is None:
            raise serializers.ValidationError(
                {"detail": "Company context is required to validate a warehouse."}
            )

        is_default = attrs.get(
            "is_default",
            getattr(self.instance, "is_default", False),
        )
        is_active = attrs.get(
            "is_active",
            getattr(self.instance, "is_active", True),
        )
        if is_default and is_active:
            existing = Warehouse.objects.filter(
                company_id=company_id,
                is_default=True,
                is_active=True,
            )
            if self.instance is not None:
                existing = existing.exclude(pk=self.instance.pk)
            if existing.exists():
                raise serializers.ValidationError({
                    "is_default": "This company already has an active default warehouse."
                })
        return attrs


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


class StockTransferItemInputSerializer(serializers.Serializer):
    product_id = serializers.IntegerField(min_value=1)
    quantity = serializers.DecimalField(
        max_digits=14, decimal_places=3, min_value=Decimal("0.001")
    )


class StockTransferCreateSerializer(serializers.Serializer):
    source_warehouse_id = serializers.IntegerField(min_value=1)
    destination_warehouse_id = serializers.IntegerField(min_value=1)
    idempotency_key = serializers.CharField(max_length=100, trim_whitespace=True)
    items = StockTransferItemInputSerializer(many=True, allow_empty=False)
    reference = serializers.CharField(max_length=100, required=False, allow_blank=True)
    notes = serializers.CharField(required=False, allow_blank=True)

    def validate(self, attrs):
        if attrs["source_warehouse_id"] == attrs["destination_warehouse_id"]:
            raise serializers.ValidationError({
                "destination_warehouse_id": "Must be different from the source warehouse."
            })
        ids = [item["product_id"] for item in attrs["items"]]
        if len(ids) != len(set(ids)):
            raise serializers.ValidationError({
                "items": "Duplicate product IDs are not allowed."
            })
        if not attrs["idempotency_key"].strip():
            raise serializers.ValidationError({
                "idempotency_key": "This field cannot be blank."
            })
        return attrs


class StockTransferItemSerializer(serializers.ModelSerializer):
    class Meta:
        from .models import StockTransferItem
        model = StockTransferItem
        fields = ["id", "product_id", "quantity"]
        read_only_fields = fields


class StockTransferSerializer(serializers.ModelSerializer):
    items = StockTransferItemSerializer(many=True, read_only=True)
    source_warehouse_name = serializers.CharField(source="source_warehouse.name", read_only=True)
    destination_warehouse_name = serializers.CharField(source="destination_warehouse.name", read_only=True)

    class Meta:
        from .models import StockTransfer
        model = StockTransfer
        fields = [
            "id", "company_id", "source_warehouse", "source_warehouse_name",
            "destination_warehouse", "destination_warehouse_name", "status",
            "reference", "notes", "created_by", "created_at", "items",
        ]
        read_only_fields = fields


class StockCountItemInputSerializer(serializers.Serializer):
    product_id = serializers.IntegerField(min_value=1)
    counted_quantity = serializers.DecimalField(max_digits=14, decimal_places=3, min_value=0)


class StockCountCreateSerializer(serializers.Serializer):
    warehouse_id = serializers.IntegerField(min_value=1)
    idempotency_key = serializers.CharField(max_length=100, trim_whitespace=True)
    items = StockCountItemInputSerializer(many=True, allow_empty=False)
    reference = serializers.CharField(max_length=100, required=False, allow_blank=True)
    notes = serializers.CharField(required=False, allow_blank=True)

    def validate(self, attrs):
        ids = [item["product_id"] for item in attrs["items"]]
        if len(ids) != len(set(ids)):
            raise serializers.ValidationError({"items": "Duplicate product IDs are not allowed."})
        if not attrs["idempotency_key"].strip():
            raise serializers.ValidationError({"idempotency_key": "This field cannot be blank."})
        return attrs


class StockCountItemSerializer(serializers.ModelSerializer):
    class Meta:
        from .models import StockCountItem
        model = StockCountItem
        fields = ["id", "product_id", "system_quantity", "counted_quantity", "variance"]
        read_only_fields = fields


class StockCountSerializer(serializers.ModelSerializer):
    items = StockCountItemSerializer(many=True, read_only=True)
    warehouse_name = serializers.CharField(source="warehouse.name", read_only=True)

    class Meta:
        from .models import StockCount
        model = StockCount
        fields = ["id", "company_id", "warehouse", "warehouse_name", "status", "reference", "notes", "created_by", "completed_at", "items"]
        read_only_fields = fields


# ---------------------------------------------------------------------------
# Schema-only serializers (OpenAPI documentation; not used at runtime).
# ---------------------------------------------------------------------------


class StockOutManyResponseSerializer(serializers.Serializer):
    operation_id = serializers.IntegerField()
    idempotency_key = serializers.CharField()
    created = serializers.BooleanField(help_text="False when the idempotency key was replayed.")
    movements = StockMovementSerializer(many=True)


class StockTransferCreateResponseSerializer(serializers.Serializer):
    created = serializers.BooleanField(help_text="False when the idempotency key was replayed.")
    transfer = StockTransferSerializer()


class StockCountCreateResponseSerializer(serializers.Serializer):
    created = serializers.BooleanField(help_text="False when the idempotency key was replayed.")
    stock_count = StockCountSerializer()
