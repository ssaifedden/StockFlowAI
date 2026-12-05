import json
import urllib.error
import urllib.request
from dataclasses import dataclass

from django.conf import settings
from rest_framework.authentication import BaseAuthentication, get_authorization_header
from rest_framework.exceptions import APIException, AuthenticationFailed


class AuthServiceUnavailable(APIException):
    status_code = 503
    default_detail = "Authentication service is unavailable."


@dataclass
class Principal:
    id: int
    company_id: int
    email: str
    full_name: str
    roles: tuple
    permissions: frozenset
    is_authenticated: bool = True


class AuthServiceAuthentication(BaseAuthentication):
    def authenticate(self, request):
        parts = get_authorization_header(request).split()
        if not parts:
            return None
        if len(parts) != 2 or parts[0].lower() != b"token":
            raise AuthenticationFailed("Invalid authorization header.")

        token = parts[1].decode("utf-8")
        secret = settings.AUTH_SERVICE_SHARED_SECRET
        if not secret:
            raise AuthServiceUnavailable("AUTH_SERVICE_SHARED_SECRET is not configured.")

        payload = json.dumps({"token": token}).encode()
        req = urllib.request.Request(
            f"{settings.AUTH_SERVICE_URL}/api/auth/internal/introspect/",
            data=payload,
            headers={"X-Service-Token": secret, "Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=3) as response:
                data = json.loads(response.read().decode())
        except urllib.error.HTTPError as exc:
            if exc.code in (401, 403):
                raise AuthenticationFailed("Token introspection denied.") from exc
            raise AuthServiceUnavailable() from exc
        except (urllib.error.URLError, TimeoutError, ValueError) as exc:
            raise AuthServiceUnavailable() from exc

        if not data.get("active"):
            raise AuthenticationFailed("Invalid or expired token.")

        claims = data.get("user") or {}
        try:
            principal = Principal(
                id=int(claims["id"]),
                company_id=int(claims["company_id"]),
                email=claims["email"],
                full_name=claims["full_name"],
                roles=tuple(claims.get("roles") or ()),
                permissions=frozenset(claims.get("permissions") or ()),
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise AuthenticationFailed("Invalid identity claims.") from exc
        return principal, {"token": token}
