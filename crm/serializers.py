
from rest_framework import serializers

from .models import Customer, Supplier


class CustomerSerializer(serializers.ModelSerializer):



    credit_limit = serializers.DecimalField(
        max_digits=14,
        decimal_places=2,
        min_value=0
    )

    class Meta:
        model = Customer
        fields = [
            'id',
            'company_id',
            'name',
            'email',
            'phone',
            'address',
            'ice',
            'credit_limit',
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


class SupplierSerializer(serializers.ModelSerializer):


    lead_time_days = serializers.IntegerField(
        min_value=0
    )

    class Meta:
        model = Supplier
        fields = [
            'id',
            'company_id',
            'name',
            'email',
            'phone',
            'address',
            'ice',
            'lead_time_days',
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
        
