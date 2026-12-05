from decimal import Decimal, ROUND_HALF_UP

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
            'tax_rate',
            'tax_amount',
        ]

        read_only_fields = [
            'id',
            'subtotal',
            'tax_rate',
            'tax_amount',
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
            'tax_total',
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
            'tax_total',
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

    @staticmethod
    def _build_order_items(order, items_data, line_tax=None):
        line_tax = line_tax or []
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
                tax_rate=item.get('tax_rate', Decimal('0.00')),
                tax_amount=(line_tax[index]['tax_amount'] if index < len(line_tax) else Decimal('0.00')),
            )
            for index, item in enumerate(items_data)
        ]

    def create(self, validated_data):
        items_data = validated_data.pop('items', [])
        discount = validated_data.pop('discount', Decimal('0.00'))

        company_id = validated_data.get('company_id') or self.context.get('company_id')
        product_map = {p.pk: p for p in Product.objects.using('catalog').filter(company_id=company_id, pk__in=[i['product_id'] for i in items_data])}
        for item in items_data:
            item['tax_rate'] = product_map[item['product_id']].tax_rate

        try:
            totals = calculate_order_totals(items_data, discount)
        except ValueError as exc:
            raise serializers.ValidationError({'discount': str(exc)})

        with transaction.atomic(using='sales'):
            order = SalesOrder.objects.using('sales').create(
                **validated_data,
                **{key: value for key, value in totals.items() if key != 'line_tax'}
            )
            SalesOrderItem.objects.using('sales').bulk_create(
                self._build_order_items(order, items_data, totals['line_tax'])
            )

        return order

    def update(self, instance, validated_data):
        items_data = validated_data.pop('items', None)
        requested_discount = validated_data.pop('discount', None)

        with transaction.atomic(using='sales'):
            # Lock and re-read the order so a concurrent confirmation cannot
            # be bypassed by a stale serializer instance.
            company_id = self.context.get("company_id", instance.company_id)
            order = SalesOrder.objects.using('sales').select_for_update().get(
                pk=instance.pk,
                company_id=company_id,
            )
            if order.status != SalesOrder.Status.DRAFT:
                raise serializers.ValidationError(
                    "Only draft orders can be modified."
                )

            if items_data is None:
                items_data = list(
                    order.items.using('sales').values(
                        'product_id', 'quantity', 'unit_price', 'tax_rate'
                    )
                )

            if items_data is not None and any('tax_rate' not in item for item in items_data):
                product_map = {
                    product.pk: product
                    for product in Product.objects.using('catalog').filter(
                        company_id=company_id,
                        pk__in=[item['product_id'] for item in items_data],
                        is_active=True,
                    )
                }
                for item in items_data:
                    if 'tax_rate' not in item:
                        item['tax_rate'] = product_map[item['product_id']].tax_rate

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
                if attr != 'line_tax':
                    setattr(order, attr, value)

            order.save(using='sales')

            if 'items' in self.initial_data:
                order.items.using('sales').all().delete()
                SalesOrderItem.objects.using('sales').bulk_create(
                    self._build_order_items(order, items_data, totals['line_tax'])
                )

        return order
