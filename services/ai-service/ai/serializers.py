"""Schema-only serializers for the OpenAPI document (drf-spectacular).

The AI views return hand-built dictionaries; these classes describe their keys
for Swagger and are never used to validate or render data.
"""
from rest_framework import serializers

from .forecasting import ML_MODEL, MODELS
from .replenishment import RISK_ORDER

MODEL_CHOICES = list(MODELS) + [ML_MODEL]
LEAD_TIME_SOURCES = ["MEASURED", "SUPPLIER", "DEFAULT"]
REASON_CODES = [
    "STOCKOUT_BEFORE_DELIVERY",
    "NO_RECENT_DEMAND",
    "BELOW_REORDER_POINT",
    "BELOW_MINIMUM",
    "LEAD_TIME_ASSUMED",
]


class DetailResponseSerializer(serializers.Serializer):
    detail = serializers.CharField()


class ReplenishmentSummarySerializer(serializers.Serializer):
    products = serializers.IntegerField(help_text="Active products evaluated.")
    high_risk = serializers.IntegerField()
    medium_risk = serializers.IntegerField()
    suggested_lines = serializers.IntegerField(help_text="Products with a suggested quantity above zero.")
    suggested_value = serializers.FloatField(help_text="Estimated cost of all suggested lines.")


class ReplenishmentItemSerializer(serializers.Serializer):
    product_id = serializers.IntegerField()
    sku = serializers.CharField()
    product_name = serializers.CharField()
    unit = serializers.CharField()
    on_hand = serializers.FloatField()
    on_order = serializers.FloatField(help_text="Open purchase quantity not yet received.")
    minimum_stock = serializers.FloatField()
    avg_daily_demand = serializers.FloatField(help_text="Forecast mean daily demand.")
    weekly_demand = serializers.FloatField()
    days_of_stock = serializers.FloatField(allow_null=True, help_text="null when there is no demand.")
    lead_time_days = serializers.FloatField()
    lead_time_source = serializers.ChoiceField(choices=LEAD_TIME_SOURCES)
    lead_time_samples = serializers.IntegerField(help_text="Receipts used when the lead time is MEASURED, else 0.")
    safety_stock = serializers.FloatField()
    reorder_point = serializers.FloatField()
    suggested_quantity = serializers.IntegerField()
    risk = serializers.ChoiceField(choices=list(RISK_ORDER))
    supplier_id = serializers.IntegerField(allow_null=True, help_text="Supplier of the last purchase line.")
    supplier_name = serializers.CharField(allow_null=True)
    unit_cost = serializers.FloatField(allow_null=True)
    suggested_value = serializers.FloatField(allow_null=True)
    model = serializers.ChoiceField(choices=MODEL_CHOICES, help_text="Forecast model selected for this product.")
    wape = serializers.FloatField(allow_null=True, help_text="Holdout weekly WAPE of the selected model.")
    reasons = serializers.ListField(child=serializers.ChoiceField(choices=REASON_CODES))


class MlModelSerializer(serializers.Serializer):
    name = serializers.CharField(help_text="Always gradient_boosting.")
    available = serializers.BooleanField(help_text="False when there are too few products or days to train it.")
    trained_products = serializers.IntegerField(help_text="Products whose history trained the model.")
    training_samples = serializers.IntegerField(help_text="Rows (product x day x week ahead) used for training.")
    feature_importance = serializers.DictField(
        child=serializers.FloatField(), help_text="Share of the model's splits explained by each feature (sums to 1)."
    )


class ReplenishmentResponseSerializer(serializers.Serializer):
    generated_at = serializers.DateTimeField()
    model_version = serializers.CharField()
    service_level = serializers.FloatField()
    review_days = serializers.IntegerField()
    history_days = serializers.IntegerField()
    ml_model = MlModelSerializer()
    currency = serializers.CharField(help_text='Always "MAD".')
    summary = ReplenishmentSummarySerializer()
    items = ReplenishmentItemSerializer(many=True, help_text="Sorted by risk, then days of stock, then name.")


class ForecastHistoryPointSerializer(serializers.Serializer):
    date = serializers.DateField()
    quantity = serializers.FloatField()


class ForecastPointSerializer(serializers.Serializer):
    date = serializers.DateField()
    quantity = serializers.FloatField()
    lower = serializers.FloatField(help_text="Lower bound of the 80 % band.")
    upper = serializers.FloatField(help_text="Upper bound of the 80 % band.")


class ForecastModelScoreSerializer(serializers.Serializer):
    name = serializers.CharField(help_text="Candidate model: one of " + ", ".join(MODEL_CHOICES) + ".")
    wape = serializers.FloatField(allow_null=True, help_text="Holdout weekly WAPE; null if not measurable.")
    selected = serializers.BooleanField()


class ForecastEvidenceSerializer(serializers.Serializer):
    history_days = serializers.IntegerField()
    total_demand = serializers.FloatField()
    active_days = serializers.IntegerField(help_text="Days with demand above zero.")
    weekly_demand = serializers.FloatField()
    holdout_days = serializers.IntegerField()


class ForecastResponseSerializer(serializers.Serializer):
    product_id = serializers.IntegerField()
    generated_at = serializers.DateTimeField()
    horizon_days = serializers.IntegerField()
    model = serializers.ChoiceField(choices=MODEL_CHOICES)
    history = ForecastHistoryPointSerializer(many=True, help_text="Daily net demand, oldest day first.")
    forecast = ForecastPointSerializer(many=True)
    models = ForecastModelScoreSerializer(many=True)
    evidence = ForecastEvidenceSerializer()
    ml_model = MlModelSerializer()
