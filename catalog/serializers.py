from rest_framework import serializers
from .models import Category
from .models import Product



class CategorySerializer(serializers.ModelSerializer):

    class Meta:
        model = Category
        fields = [
            'id',
            'name',
            'description',
            'is_active',
            'created_at',
            'updated_at',
        ]

        read_only_fields = [
            'id',
            'created_at',
            'updated_at',
        ]



class ProductSerializer(serializers.ModelSerializer):

    category_name = serializers.CharField(
        source='category.name',
        read_only=True
    )

    def validate_purchase_price(self, value):
        if value < 0:
            raise serializers.ValidationError(
                "Purchase price cannot be negative."
            )
        return value

    def validate_selling_price(self, value):
        if value < 0:
            raise serializers.ValidationError(
                "Selling price cannot be negative."
            )
        return value
    
    def validate_tax_rate(self, value):
        if value < 0 or value > 100:
            raise serializers.ValidationError(
                "VAT rate must be between 0 and 100 percent."
            )
        return value

    def validate_sku(self, value):
        company_id = self.context['request'].user.company_id

        queryset = Product.objects.filter(
            company_id=company_id,
            sku=value
    )

        if self.instance:
            queryset = queryset.exclude(pk=self.instance.pk)

        if queryset.exists():
          raise serializers.ValidationError(
            "A product with this SKU already exists in your company."
        )

        return value
    def validate_category(self, value):
        company_id = self.context['request'].user.company_id

        if value.company_id != company_id:
            raise serializers.ValidationError(
                "You cannot use a category from another company."
            )

        if not value.is_active:
            raise serializers.ValidationError(
                "You cannot assign a product to an inactive category."
            )

        return value

    class Meta:
        model = Product
        fields = [
            'id',
            'category',
            'category_name',
            'name',
            'sku',
            'barcode',
            'description',
            'purchase_price',
            'selling_price',
            'tax_rate',
            'unit',
            'is_active',
            'created_at',
            'updated_at',
        ]

        read_only_fields = [
            'id',
            'category_name',
            'created_at',
            'updated_at',
        ]