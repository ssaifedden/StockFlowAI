from rest_framework import serializers
from .models import Category, Product

class CategorySerializer(serializers.ModelSerializer):
    def validate_name(self, value):
        # company_id is not a serializer field, so DRF cannot check the (company_id, name)
        # constraint itself; without this a duplicate reached the database and gave a 500.
        company_id = self.context["request"].user.company_id
        qs = Category.objects.filter(company_id=company_id, name__iexact=value.strip())
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError("A category with this name already exists in your company.")
        return value.strip()

    class Meta:
        model = Category
        fields = ["id", "name", "description", "is_active", "created_at", "updated_at"]
        read_only_fields = ["id", "created_at", "updated_at"]

class ProductSerializer(serializers.ModelSerializer):
    category_name = serializers.CharField(source="category.name", read_only=True)

    def validate_purchase_price(self, value):
        if value < 0:
            raise serializers.ValidationError("Purchase price cannot be negative.")
        return value

    def validate_selling_price(self, value):
        if value < 0:
            raise serializers.ValidationError("Selling price cannot be negative.")
        return value

    def validate_tax_rate(self, value):
        if value < 0 or value > 100:
            raise serializers.ValidationError("Tax rate must be between 0 and 100.")
        return value

    def validate_sku(self, value):
        company_id = self.context["request"].user.company_id
        qs = Product.objects.filter(company_id=company_id, sku=value)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError("A product with this SKU already exists in your company.")
        return value

    def validate_category(self, value):
        user = self.context["request"].user
        if value.company_id != user.company_id:
            raise serializers.ValidationError("You cannot use a category from another company.")
        if not value.is_active:
            raise serializers.ValidationError("You cannot assign a product to an inactive category.")
        return value

    class Meta:
        model = Product
        fields = ["id", "category", "category_name", "name", "sku", "barcode", "description", "purchase_price", "tax_rate", "selling_price", "unit", "is_active", "created_at", "updated_at"]
        read_only_fields = ["id", "category_name", "created_at", "updated_at"]
