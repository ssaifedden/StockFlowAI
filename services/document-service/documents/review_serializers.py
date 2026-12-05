from rest_framework import serializers

from .models import ExtractedField


class ExtractedFieldReviewInputSerializer(serializers.Serializer):
    review_status = serializers.ChoiceField(
        choices=(
            (ExtractedField.ReviewStatus.ACCEPTED, "Accepted"),
            (ExtractedField.ReviewStatus.CORRECTED, "Corrected"),
            (ExtractedField.ReviewStatus.REJECTED, "Rejected"),
        )
    )
    reviewed_value = serializers.JSONField(required=False)

    def validate(self, attrs):
        if (
            attrs["review_status"] == ExtractedField.ReviewStatus.CORRECTED
            and ("reviewed_value" not in attrs or attrs["reviewed_value"] is None)
        ):
            raise serializers.ValidationError({
                "reviewed_value": "A corrected value is required for the CORRECTED decision."
            })
        if (
            attrs["review_status"] != ExtractedField.ReviewStatus.CORRECTED
            and "reviewed_value" in attrs
        ):
            raise serializers.ValidationError({
                "reviewed_value": "Only CORRECTED decisions may provide a reviewed value."
            })
        return attrs


class ExtractedFieldOutputSerializer(serializers.ModelSerializer):
    class Meta:
        model = ExtractedField
        fields = (
            "id", "field_key", "value", "confidence", "evidence", "page_number",
            "review_status", "reviewed_value", "reviewed_by", "reviewed_at",
        )
