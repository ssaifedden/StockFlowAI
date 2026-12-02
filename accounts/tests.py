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


from contextlib import nullcontext

from rest_framework.test import APIRequestFactory

from .views import CreateUserView, UsersListView


class AccountAdministrationViewTests(SimpleTestCase):
    def setUp(self):
        self.factory = APIRequestFactory()
        self.company = SimpleNamespace(id=7)
        self.admin_user = SimpleNamespace(
            id=10,
            pk=10,
            company_id=7,
            company=self.company,
            is_authenticated=True,
        )
        self.employee_user = SimpleNamespace(
            id=11,
            pk=11,
            company_id=7,
            company=self.company,
            is_authenticated=True,
        )

    def _create_user_request(self, user, payload=None):
        request = self.factory.post(
            "/api/auth/users/create/",
            payload or {},
            format="json",
        )
        force_authenticate(request, user=user)
        return request

    @patch("accounts.views.HasRolePermission.has_permission", return_value=True)
    @patch("accounts.views.CreateUserSerializer")
    @patch("accounts.views.Role.objects.get")
    @patch("accounts.views.UserRole.objects.filter")
    def test_non_admin_cannot_assign_manager_role(
        self, user_role_filter, role_get, serializer_class, permission
    ):
        serializer = serializer_class.return_value
        serializer.is_valid.return_value = None
        serializer.validated_data = {
            "email": "new.manager@example.com",
            "full_name": "New Manager",
            "password": "StrongPassword123!",
            "role": "MANAGER",
        }
        user_role_filter.return_value.exists.return_value = False

        request = self._create_user_request(self.employee_user)
        response = CreateUserView.as_view()(request)

        self.assertEqual(response.status_code, 403)
        role_get.assert_called_once_with(name="MANAGER")

    @patch("accounts.views.HasRolePermission.has_permission", return_value=True)
    @patch("accounts.views.CreateUserSerializer")
    @patch("accounts.views.Role.objects.get")
    @patch("accounts.views.UserRole.objects.filter")
    def test_admin_can_assign_manager_role(
        self, user_role_filter, role_get, serializer_class, permission
    ):
        serializer = serializer_class.return_value
        serializer.is_valid.return_value = None
        serializer.validated_data = {
            "email": "new.manager@example.com",
            "full_name": "New Manager",
            "password": "StrongPassword123!",
            "role": "MANAGER",
        }
        role = SimpleNamespace(name="MANAGER")
        role_get.return_value = role
        user_role_filter.return_value.exists.return_value = True
        created_user = SimpleNamespace(
            id=12,
            email="new.manager@example.com",
            full_name="New Manager",
        )

        with patch("accounts.views.transaction.atomic", return_value=nullcontext()):
            with patch(
                "accounts.views.User.objects.create_user",
                return_value=created_user,
            ) as create_user:
                with patch("accounts.views.UserRole.objects.create") as assign_role:
                    request = self._create_user_request(self.admin_user)
                    response = CreateUserView.as_view()(request)

        self.assertEqual(response.status_code, 201)
        create_user.assert_called_once_with(
            email="new.manager@example.com",
            password="StrongPassword123!",
            full_name="New Manager",
            company=self.company,
        )
        assign_role.assert_called_once_with(user=created_user, role=role)

    @patch("accounts.views.HasRolePermission.has_permission", return_value=True)
    @patch("accounts.views.User.objects.filter")
    def test_users_list_is_scoped_to_authenticated_company(
        self, user_filter, permission
    ):
        user_filter.return_value.values.return_value = [
            {
                "id": 11,
                "email": "employee@example.com",
                "full_name": "Employee",
                "is_active": True,
                "company_id": 7,
            }
        ]

        request = self.factory.get("/api/auth/users/")
        force_authenticate(request, user=self.admin_user)
        response = UsersListView.as_view()(request)

        self.assertEqual(response.status_code, 200)
        user_filter.assert_called_once_with(company_id=7)
        self.assertEqual(len(response.data["users"]), 1)
        self.assertEqual(response.data["users"][0]["company_id"], 7)
