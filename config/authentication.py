import json
import urllib.error
import urllib.request

from django.conf import settings
from django.core.management.color import no_style
from django.db import connections, transaction
from rest_framework.authentication import BaseAuthentication, get_authorization_header
from rest_framework.exceptions import AuthenticationFailed, APIException

from accounts.models import Company, Role, User, UserRole


class AuthServiceUnavailable(APIException):
    status_code = 503
    default_detail = "Authentication service is temporarily unavailable."
    default_code = "auth_service_unavailable"


class AuthServiceToken:
    """Compatibility token wrapper so the legacy logout view can revoke remotely."""

    def __init__(self, token, service_url, permissions=None):
        self.key = token
        self.service_url = service_url.rstrip("/")
        self.permissions = set(permissions or [])

    def delete(self):
        request = urllib.request.Request(
            f"{self.service_url}/api/auth/logout/",
            data=b"{}",
            headers={
                "Authorization": f"Token {self.key}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=3) as response:
                if response.status not in (200, 204):
                    raise AuthServiceUnavailable()
        except (urllib.error.URLError, TimeoutError) as exc:
            raise AuthServiceUnavailable() from exc


class AuthServiceTokenAuthentication(BaseAuthentication):
    """
    Transitional adapter: verify new Auth Service tokens over its internal
    introspection API, then synchronize a minimal local user/RBAC projection
    so existing monolith business code can continue using its ORM relations.
    Legacy DRF tokens fall through to the next configured authenticator.
    """

    keyword = b"token"

    def authenticate_header(self, request):
        return "Token"

    def authenticate(self, request):
        service_url = getattr(settings, "AUTH_SERVICE_URL", "").rstrip("/")
        shared_secret = getattr(settings, "AUTH_SERVICE_SHARED_SECRET", "")
        if not service_url or not shared_secret:
            return None

        parts = get_authorization_header(request).split()
        if not parts:
            return None
        if parts[0].lower() != self.keyword:
            return None
        if len(parts) != 2:
            raise AuthenticationFailed("Invalid token header.")

        raw_token = parts[1].decode("utf-8")
        payload = json.dumps({"token": raw_token}).encode("utf-8")
        introspection = urllib.request.Request(
            f"{service_url}/api/auth/internal/introspect/",
            data=payload,
            headers={
                "X-Service-Token": shared_secret,
                "Content-Type": "application/json",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(introspection, timeout=3) as response:
                result = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            if exc.code in (401, 403):
                raise AuthenticationFailed("Token introspection was rejected.") from exc
            raise AuthServiceUnavailable() from exc
        except (urllib.error.URLError, TimeoutError, ValueError) as exc:
            raise AuthServiceUnavailable() from exc

        if not result.get("active"):
            # Let the legacy TokenAuthentication try old, pre-cutover tokens.
            return None

        claims = result.get("user") or {}
        user = self._sync_local_projection(claims)
        return user, AuthServiceToken(raw_token, service_url, claims.get("permissions") or [])

    def _sync_local_projection(self, claims):
        try:
            user_id = int(claims["id"])
            company_id = int(claims["company_id"])
            email = claims["email"]
            full_name = claims["full_name"]
            role_names = set(claims.get("roles") or [])
        except (KeyError, TypeError, ValueError) as exc:
            raise AuthenticationFailed("Auth Service returned invalid identity claims.") from exc

        if not Company.objects.using("default").filter(pk=company_id).exists():
            raise AuthenticationFailed("The user's company is not available in this service.")

        with transaction.atomic(using="default"):
            user = User.objects.using("default").filter(pk=user_id).first()
            if user is not None and user.company_id != company_id:
                raise AuthenticationFailed("Identity tenant does not match local tenant data.")

            if user is None:
                user = User(
                    id=user_id,
                    company_id=company_id,
                    email=email,
                    full_name=full_name,
                    is_active=True,
                    is_staff=False,
                )
                user.set_unusable_password()
                user.save(using="default")
                statements = connections["default"].ops.sequence_reset_sql(
                    no_style(), [User]
                )
                with connections["default"].cursor() as cursor:
                    for statement in statements:
                        cursor.execute(statement)
            else:
                changed = []
                if user.email != email:
                    user.email = email
                    changed.append("email")
                if user.full_name != full_name:
                    user.full_name = full_name
                    changed.append("full_name")
                if not user.is_active:
                    user.is_active = True
                    changed.append("is_active")
                if changed:
                    user.save(using="default", update_fields=changed)

            current_roles = set(
                UserRole.objects.using("default")
                .filter(user_id=user_id)
                .values_list("role__name", flat=True)
            )
            if current_roles != role_names:
                roles = list(
                    Role.objects.using("default").filter(name__in=role_names)
                )
                found_names = {role.name for role in roles}
                if found_names != role_names:
                    raise AuthServiceUnavailable(
                        "Auth Service role catalogue is not synchronized with the legacy projection."
                    )
                UserRole.objects.using("default").filter(user_id=user_id).delete()
                UserRole.objects.using("default").bulk_create([
                    UserRole(user_id=user_id, role_id=role.id) for role in roles
                ])

        return user
