from types import SimpleNamespace
from unittest.mock import Mock, patch

from django.core.exceptions import ValidationError as DjangoValidationError
from django.test import SimpleTestCase
from rest_framework import serializers
from rest_framework.test import APIRequestFactory, force_authenticate

from .serializers import CreateUserSerializer, LoginSerializer
from .views import LogoutView


class LoginSerializerTests(SimpleTestCase):
    @patch("accounts.serializers.authenticate")
    def test_valid_credentials_add_user_to_validated_data(self, authenticate):
        user = SimpleNamespace(is_active=True, email="member@example.com")
        authenticate.return_value = user

        serializer = LoginSerializer(
            data={"email": "member@example.com", "password": "StrongPassword123!"},
            context={"request": None},
        )

        self.assertTrue(serializer.is_valid(), serializer.errors)
        self.assertIs(serializer.validated_data["user"], user)

    @patch("accounts.serializers.authenticate", return_value=None)
    def test_invalid_credentials_are_rejected(self, authenticate):
        serializer = LoginSerializer(
            data={"email": "member@example.com", "password": "wrong-password"},
            context={"request": None},
        )

        self.assertFalse(serializer.is_valid())
        self.assertIn("detail", serializer.errors)


class CreateUserSerializerTests(SimpleTestCase):
    @patch(
        "accounts.serializers.password_validation.validate_password",
        side_effect=DjangoValidationError(["This password is too common."]),
    )
    def test_password_policy_errors_are_returned_as_serializer_errors(
        self, validate_password
    ):
        serializer = CreateUserSerializer(
            data={
                "email": "member@example.com",
                "full_name": "Test Member",
                "password": "password123",
                "role": "EMPLOYEE",
            }
        )

        with self.assertRaises(serializers.ValidationError) as error:
            serializer.validate_password("password123")

        self.assertIn("This password is too common.", error.exception.detail)
        validate_password.assert_called_once()


class LogoutViewTests(SimpleTestCase):
    def test_logout_deletes_the_current_authentication_token(self):
        token = Mock()
        user = SimpleNamespace(
            id=1,
            pk=1,
            is_authenticated=True,
            email="member@example.com",
        )
        request = APIRequestFactory().post("/api/auth/logout/")
        force_authenticate(request, user=user, token=token)

        response = LogoutView.as_view()(request)

        self.assertEqual(response.status_code, 204)
        token.delete.assert_called_once_with()


class RolePermissionMixinTests(SimpleTestCase):
    def test_permission_mixin_maps_read_and_write_methods(self):
        from .permissions import RolePermissionRequiredMixin

        class DummyView(RolePermissionRequiredMixin):
            permission_map = {"read": "VIEW_STOCK", "write": "MANAGE_STOCK"}

        view = DummyView()
        view.request = SimpleNamespace(method="GET")
        view.get_permissions()
        self.assertEqual(view.required_permission, "VIEW_STOCK")

        view.request = SimpleNamespace(method="POST")
        view.get_permissions()
        self.assertEqual(view.required_permission, "MANAGE_STOCK")

    def test_missing_permission_mapping_fails_closed(self):
        from .permissions import RolePermissionRequiredMixin

        class DummyView(RolePermissionRequiredMixin):
            permission_map = {}

        view = DummyView()
        view.request = SimpleNamespace(method="GET")
        view.get_permissions()
        self.assertIsNone(view.required_permission)
