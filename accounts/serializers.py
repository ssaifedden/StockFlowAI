from django.contrib.auth import authenticate, password_validation
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from .models import User, Role


class LoginSerializer(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(
        write_only=True,
        trim_whitespace=False,
        style={"input_type": "password"},
    )

    def validate(self, attrs):
        user = authenticate(
            request=self.context.get("request"),
            username=attrs["email"],
            password=attrs["password"],
        )

        if user is None:
            raise serializers.ValidationError(
                {"detail": "Invalid email or password."}
            )

        attrs["user"] = user
        return attrs


class CreateUserSerializer(serializers.Serializer):
    email = serializers.EmailField()
    full_name = serializers.CharField(max_length=150, trim_whitespace=True)
    password = serializers.CharField(
        write_only=True,
        min_length=8,
        trim_whitespace=False,
        style={"input_type": "password"},
    )
    role = serializers.ChoiceField(
        choices=["ADMIN", "MANAGER", "EMPLOYEE"]
    )

    def validate_email(self, value):
        value = User.objects.normalize_email(value).strip()
        if User.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError(
                "A user with this email already exists."
            )
        return value

    def validate_full_name(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("Full name cannot be empty.")
        return value

    def validate_password(self, value):
        user = User(
            email=self.initial_data.get("email", ""),
            full_name=self.initial_data.get("full_name", ""),
        )
        try:
            password_validation.validate_password(value, user=user)
        except DjangoValidationError as error:
            # Django's validators raise Django ValidationError; convert it
            # so DRF returns HTTP 400 instead of an unhandled server error.
            raise serializers.ValidationError(error.messages) from error
        return value

    def validate_role(self, value):
        if not Role.objects.filter(name=value).exists():
            raise serializers.ValidationError("Invalid role.")
        return value


class UpdateUserSerializer(serializers.Serializer):
    full_name = serializers.CharField(
        max_length=150,
        required=False,
        trim_whitespace=True,
    )
    is_active = serializers.BooleanField(required=False)
    role = serializers.ChoiceField(
        choices=["ADMIN", "MANAGER", "EMPLOYEE"],
        required=False,
    )

    def validate_full_name(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("Full name cannot be empty.")
        return value

    def validate_role(self, value):
        if not Role.objects.filter(name__iexact=value).exists():
            raise serializers.ValidationError("Invalid role.")
        return value

    def validate(self, attrs):
        if not attrs:
            raise serializers.ValidationError(
                "Provide at least one field to update."
            )
        return attrs
