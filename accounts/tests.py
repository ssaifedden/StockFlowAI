from types import SimpleNamespace
from unittest.mock import Mock, patch

from django.test import SimpleTestCase
from rest_framework.test import APIRequestFactory, force_authenticate

from .serializers import LoginSerializer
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


class LogoutViewTests(SimpleTestCase):
    def test_logout_deletes_the_current_authentication_token(self):
        token = Mock()
        user = SimpleNamespace(is_authenticated=True, email="member@example.com")
        request = APIRequestFactory().post("/accounts/logout/")
        force_authenticate(request, user=user, token=token)

        response = LogoutView.as_view()(request)

        self.assertEqual(response.status_code, 204)
        token.delete.assert_called_once_with()
