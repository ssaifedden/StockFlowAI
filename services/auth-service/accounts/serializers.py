from django.contrib.auth import authenticate, password_validation
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from .models import Company, User


class LoginSerializer(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True, trim_whitespace=False)

    def validate(self, attrs):
        user = authenticate(
            request=self.context.get("request"),
            username=attrs["email"],
            password=attrs["password"],
        )
        if user is None or not user.is_active:
            raise serializers.ValidationError({"detail": "Invalid email or password."})
        attrs["user"] = user
        return attrs


class CreateUserSerializer(serializers.Serializer):
    email = serializers.EmailField()
    full_name = serializers.CharField(max_length=150, trim_whitespace=True)
    password = serializers.CharField(write_only=True, min_length=8, trim_whitespace=False)
    role = serializers.ChoiceField(choices=["ADMIN", "MANAGER", "EMPLOYEE"])

    def validate_email(self, value):
        value = User.objects.normalize_email(value).strip().lower()
        if User.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError("A user with this email already exists.")
        return value

    def validate_full_name(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("Full name cannot be empty.")
        return value

    def validate_password(self, value):
        user = User(email=self.initial_data.get("email", ""), full_name=self.initial_data.get("full_name", ""))
        try:
            password_validation.validate_password(value, user=user)
        except DjangoValidationError as exc:
            raise serializers.ValidationError(exc.messages) from exc
        return value



class UpdateUserSerializer(serializers.Serializer):
    full_name = serializers.CharField(max_length=150, trim_whitespace=True, required=False)
    is_active = serializers.BooleanField(required=False)
    role = serializers.ChoiceField(choices=["ADMIN", "MANAGER", "EMPLOYEE"], required=False)

    def validate_full_name(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("Full name cannot be empty.")
        return value

    def validate(self, attrs):
        if not attrs:
            raise serializers.ValidationError("At least one field must be provided.")
        return attrs


class CompanySerializer(serializers.ModelSerializer):
    class Meta:
        model = Company
        fields = [
            "id", "name", "email", "phone", "address", "ice",
            "if_number", "rc_number", "tp_number", "bank_details", "payment_terms",
        ]
        read_only_fields = ["id"]

    def validate_name(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("Company name cannot be empty.")
        return value

    def validate_ice(self, value):
        value = (value or "").strip()
        if value and (len(value) != 15 or not value.isdigit()):
            raise serializers.ValidationError("The ICE has exactly 15 digits.")
        return value


# --- Schema-only serializers -------------------------------------------------
# These describe the hand-built JSON payloads of the APIViews for the OpenAPI
# schema (drf-spectacular). They are never used to validate or render data.


class DetailResponseSerializer(serializers.Serializer):
    detail = serializers.CharField()


class LoginUserResponseSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    email = serializers.EmailField()
    full_name = serializers.CharField()
    company_id = serializers.IntegerField()


class LoginResponseSerializer(serializers.Serializer):
    message = serializers.CharField()
    token = serializers.CharField(help_text='Send as "Authorization: Token <token>".')
    user = LoginUserResponseSerializer()


class MeResponseSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    email = serializers.EmailField()
    full_name = serializers.CharField()
    company_id = serializers.IntegerField()
    roles = serializers.ListField(child=serializers.CharField())
    permissions = serializers.ListField(
        child=serializers.CharField(), help_text="Permission codes granted through the user's roles."
    )


class UserSummaryResponseSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    email = serializers.EmailField()
    full_name = serializers.CharField()
    is_active = serializers.BooleanField()
    company_id = serializers.IntegerField()
    roles = serializers.ListField(child=serializers.CharField())


class UsersListResponseSerializer(serializers.Serializer):
    users = UserSummaryResponseSerializer(many=True)


class CreatedUserResponseSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    email = serializers.EmailField()
    full_name = serializers.CharField()
    role = serializers.CharField()


class CreateUserResponseSerializer(serializers.Serializer):
    message = serializers.CharField()
    user = CreatedUserResponseSerializer()


class UpdateUserResponseSerializer(serializers.Serializer):
    message = serializers.CharField()
    user = UserSummaryResponseSerializer()
