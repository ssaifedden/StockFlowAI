from decimal import Decimal, ROUND_HALF_UP

from django.db import transaction
from rest_framework import serializers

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
