"""Schema-only serializers for the OpenAPI document (drf-spectacular).

The reporting views return hand-built dictionaries; these classes describe
their keys for Swagger and are never used to validate or render data.
Decimal amounts are rendered as JSON numbers by DRF's JSON encoder.
"""
from rest_framework import serializers


PROJECTION_HELP = 'Always "eventually_consistent": figures come from the event projection.'


def _amount(help_text=None):
    return serializers.FloatField(help_text=help_text)


class SalesOverviewResponseSerializer(serializers.Serializer):
    date_from = serializers.DateField()
    date_to = serializers.DateField()
    invoice_count = serializers.IntegerField(help_text="Issued invoices in the period, excluding voided ones.")
    invoiced = _amount("Sum of invoice totals.")
    collected = _amount("Payments recorded against those invoices.")
    outstanding = _amount("invoiced - collected.")
    subtotal = _amount()
    discounts = _amount()
    tax = _amount()
    currency = serializers.CharField(help_text='Always "MAD".')
    projection = serializers.CharField(help_text=PROJECTION_HELP)


class SalesTrendBucketSerializer(serializers.Serializer):
    period = serializers.DateField(help_text="Bucket day, or first day of the month when period=month.")
    invoice_count = serializers.IntegerField()
    invoiced = _amount()


class SalesTrendResponseSerializer(serializers.Serializer):
    period = serializers.CharField(help_text='"day" or "month".')
    date_from = serializers.DateField()
    date_to = serializers.DateField()
    results = SalesTrendBucketSerializer(many=True)
    projection = serializers.CharField(help_text=PROJECTION_HELP)


class TopProductSerializer(serializers.Serializer):
    product_id = serializers.IntegerField(allow_null=True)
    product_name = serializers.CharField(allow_null=True)
    sku = serializers.CharField(allow_null=True)
    quantity_sold = _amount()
    sales_total = _amount()


class TopProductsResponseSerializer(serializers.Serializer):
    date_from = serializers.DateField()
    date_to = serializers.DateField()
    results = TopProductSerializer(many=True)
    projection = serializers.CharField(help_text=PROJECTION_HELP)


class InventorySummaryResponseSerializer(serializers.Serializer):
    date_from = serializers.DateField()
    date_to = serializers.DateField()
    units_received = _amount()
    units_issued = _amount()
    net_adjustment = _amount()
    transferred_units = _amount()
    stock_count_variance_net = _amount("Sum of counted - system quantity over completed stock counts.")
    tracked_products = serializers.IntegerField(help_text="Distinct products that moved in the period.")
    projection = serializers.CharField(help_text=PROJECTION_HELP)
    note = serializers.CharField()


class PurchaseCurrencyTotalsSerializer(serializers.Serializer):
    currency = serializers.CharField(help_text='Order currency, or "UNKNOWN" when the event had none.')
    order_count = serializers.IntegerField()
    subtotal = _amount()
    discount = _amount()
    total = _amount()


class PurchasesSummaryResponseSerializer(serializers.Serializer):
    date_from = serializers.DateField()
    date_to = serializers.DateField()
    order_count = serializers.IntegerField(help_text="Submitted orders not currently cancelled.")
    approved_order_count = serializers.IntegerField()
    cancelled_order_count = serializers.IntegerField()
    goods_receipt_count = serializers.IntegerField()
    supplier_return_count = serializers.IntegerField()
    ordered_totals_by_currency = PurchaseCurrencyTotalsSerializer(many=True)
    projection = serializers.CharField(help_text=PROJECTION_HELP)
    note = serializers.CharField()


class DashboardResponseSerializer(serializers.Serializer):
    date_from = serializers.DateField()
    date_to = serializers.DateField()
    sales = SalesOverviewResponseSerializer(allow_null=True, help_text="null without VIEW_INVOICES.")
    inventory = InventorySummaryResponseSerializer(allow_null=True, help_text="null without VIEW_STOCK.")
    purchases = PurchasesSummaryResponseSerializer(allow_null=True, help_text="null without VIEW_PURCHASES.")
    projection = serializers.CharField(help_text=PROJECTION_HELP)
