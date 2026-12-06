import hmac

from django.conf import settings
from django.db import transaction
from rest_framework import status
from rest_framework.authtoken.models import Token
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiResponse, extend_schema

from .models import Company, Role, User, UserRole
from .permissions import HasPermissionCode, user_role_names
from .serializers import (
    CompanySerializer,
    CreateUserResponseSerializer,
    CreateUserSerializer,
    DetailResponseSerializer,
    LoginResponseSerializer,
    LoginSerializer,
    MeResponseSerializer,
    UpdateUserResponseSerializer,
    UpdateUserSerializer,
    UsersListResponseSerializer,
)

VALIDATION_ERROR = OpenApiResponse(OpenApiTypes.OBJECT, description="Validation errors keyed by field name.")


class HealthView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    # Docker and orchestrator probes must not consume anonymous API quota.
    # Keep this endpoint public and unthrottled; business/auth endpoints retain
    # their configured global or scoped throttling.
    throttle_classes = []

    def get(self, request):
        return Response({"service": "auth-service", "status": "ok"})


class LoginView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "login"

    @extend_schema(
        summary="Log in and obtain an API token",
        request=LoginSerializer,
        responses={
            200: LoginResponseSerializer,
            400: OpenApiResponse(OpenApiTypes.OBJECT, description="Invalid email or password, or missing fields."),
            401: DetailResponseSerializer,
        },
        auth=[],
    )
    def post(self, request):
        serializer = LoginSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        user = serializer.validated_data["user"]
        with transaction.atomic():
            locked = User.objects.select_for_update().get(pk=user.pk)
            if not locked.is_active:
                return Response({"detail": "Invalid email or password."}, status=401)
            Token.objects.filter(user=locked).delete()
            token = Token.objects.create(user=locked)
        return Response({
            "message": "Login successful",
            "token": token.key,
            "user": {
                "id": locked.id,
                "email": locked.email,
                "full_name": locked.full_name,
                "company_id": locked.company_id,
            },
        })


class LogoutView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        summary="Log out and revoke the current token",
        request=None,
        responses={204: None},
    )
    def post(self, request):
        if getattr(request.auth, "delete", None):
            request.auth.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


def user_permission_codes(user):
    codes = (
        UserRole.objects.filter(user=user)
        .values_list("role__permission_assignments__permission__code", flat=True)
        .distinct()
    )
    return sorted(code for code in codes if code)


class MeView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(summary="Current user profile, roles and permissions", responses={200: MeResponseSerializer})
    def get(self, request):
        # Permissions are returned so the frontend can hide actions the user
        # cannot perform; every service still enforces them server-side.
        return Response({
            "id": request.user.id,
            "email": request.user.email,
            "full_name": request.user.full_name,
            "company_id": request.user.company_id,
            "roles": user_role_names(request.user),
            "permissions": user_permission_codes(request.user),
        })


class IntrospectView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    # Service-to-service only (shared secret below). Every API request of every
    # service is introspected here, so the anonymous 30/hour throttle would make
    # the whole platform answer 503 after a few dozen requests.
    throttle_classes = []

    def post(self, request):
        expected = settings.SERVICE_SHARED_SECRET
        supplied = request.headers.get("X-Service-Token", "")
        if not expected or not hmac.compare_digest(expected, supplied):
            return Response({"detail": "Forbidden"}, status=status.HTTP_403_FORBIDDEN)
        raw_token = request.data.get("token", "")
        if not isinstance(raw_token, str) or not raw_token:
            return Response({"detail": "token is required"}, status=400)
        try:
            token = Token.objects.select_related("user", "user__company").get(key=raw_token)
        except Token.DoesNotExist:
            return Response({"active": False}, status=200)
        user = token.user
        if not user.is_active:
            return Response({"active": False}, status=200)
        roles = user_role_names(user)
        permission_codes = user_permission_codes(user)
        return Response({
            "active": True,
            "user": {
                "id": user.id,
                "email": user.email,
                "full_name": user.full_name,
                "company_id": user.company_id,
                "roles": roles,
                "permissions": permission_codes,
            },
        })


class UsersListView(APIView):
    permission_classes = [IsAuthenticated, HasPermissionCode]
    required_permission = "MANAGE_USERS"

    @extend_schema(summary="List users of the company", responses={200: UsersListResponseSerializer})
    def get(self, request):
        users = User.objects.filter(company_id=request.user.company_id).order_by("id")
        return Response({"users": [{
            "id": user.id,
            "email": user.email,
            "full_name": user.full_name,
            "is_active": user.is_active,
            "company_id": user.company_id,
            "roles": user_role_names(user),
        } for user in users]})


class CreateUserView(APIView):
    permission_classes = [IsAuthenticated, HasPermissionCode]
    required_permission = "MANAGE_USERS"

    @extend_schema(
        summary="Create a user in the company",
        request=CreateUserSerializer,
        responses={201: CreateUserResponseSerializer, 400: VALIDATION_ERROR, 403: DetailResponseSerializer},
    )
    def post(self, request):
        serializer = CreateUserSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        roles = user_role_names(request.user)
        if data["role"] in {"ADMIN", "MANAGER"} and "ADMIN" not in roles:
            return Response({"detail": "You are not allowed to assign this role."}, status=403)
        try:
            role = Role.objects.get(name=data["role"])
        except Role.DoesNotExist:
            return Response({"role": "Selected role does not exist."}, status=400)
        with transaction.atomic():
            user = User.objects.create_user(
                email=data["email"],
                password=data["password"],
                full_name=data["full_name"],
                company_id=request.user.company_id,
            )
            UserRole.objects.create(user=user, role=role)
        return Response({
            "message": "User created successfully",
            "user": {
                "id": user.id,
                "email": user.email,
                "full_name": user.full_name,
                "role": role.name,
            },
        }, status=status.HTTP_201_CREATED)



class UpdateUserView(APIView):
    permission_classes = [IsAuthenticated, HasPermissionCode]
    required_permission = "MANAGE_USERS"

    @extend_schema(
        summary="Update a user's name, status or role",
        request=UpdateUserSerializer,
        responses={
            200: UpdateUserResponseSerializer,
            400: VALIDATION_ERROR,
            403: DetailResponseSerializer,
            404: DetailResponseSerializer,
        },
    )
    def patch(self, request, user_id):
        serializer = UpdateUserSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        try:
            target = User.objects.get(id=user_id, company_id=request.user.company_id)
        except User.DoesNotExist:
            return Response({"detail": "User not found."}, status=status.HTTP_404_NOT_FOUND)

        if target.id == request.user.id and (
            data.get("is_active") is False or "role" in data
        ):
            return Response(
                {"detail": "You cannot deactivate yourself or change your own role."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        actor_roles = set(user_role_names(request.user))
        target_roles = set(user_role_names(target))
        requested_role = data.get("role")

        # Only an ADMIN may assign privileged roles or change the status/role
        # of an existing ADMIN or MANAGER account.
        touches_privileged_account = bool(target_roles.intersection({"ADMIN", "MANAGER"}))
        requests_privileged_role = requested_role in {"ADMIN", "MANAGER"}
        changes_sensitive_state = "role" in data or "is_active" in data
        if changes_sensitive_state and (
            (touches_privileged_account or requests_privileged_role)
            and "ADMIN" not in actor_roles
        ):
            return Response(
                {"detail": "Only an ADMIN may change privileged accounts or assign privileged roles."},
                status=status.HTTP_403_FORBIDDEN,
            )

        role = None
        if requested_role:
            try:
                role = Role.objects.get(name=requested_role)
            except Role.DoesNotExist:
                return Response({"role": "Selected role does not exist."}, status=400)

        with transaction.atomic():
            changed_fields = []
            if "full_name" in data:
                target.full_name = data["full_name"]
                changed_fields.append("full_name")
            if "is_active" in data:
                target.is_active = data["is_active"]
                changed_fields.append("is_active")
            if changed_fields:
                target.save(update_fields=changed_fields)

            if role is not None:
                UserRole.objects.filter(user=target).delete()
                UserRole.objects.create(user=target, role=role)

            if data.get("is_active") is False:
                Token.objects.filter(user=target).delete()

        return Response({
            "message": "User updated successfully",
            "user": {
                "id": target.id,
                "email": target.email,
                "full_name": target.full_name,
                "is_active": target.is_active,
                "company_id": target.company_id,
                "roles": user_role_names(target),
            },
        })



def _service_secret_ok(request):
    expected = settings.SERVICE_SHARED_SECRET
    supplied = request.headers.get("X-Service-Token", "")
    return bool(expected) and hmac.compare_digest(expected, supplied)


class CompanyView(APIView):
    """The signed-in user's company profile. Every member can read it (it is
    printed on documents); only MANAGE_COMPANY may change it."""

    permission_classes = [IsAuthenticated]

    @extend_schema(summary="Get the company profile", responses={200: CompanySerializer})
    def get(self, request):
        return Response(CompanySerializer(request.user.company).data)

    @extend_schema(
        summary="Update the company profile",
        request=CompanySerializer,
        responses={200: CompanySerializer, 400: VALIDATION_ERROR, 403: DetailResponseSerializer},
    )
    def patch(self, request):
        checker = HasPermissionCode()
        self.required_permission = "MANAGE_COMPANY"
        if not checker.has_permission(request, self):
            return Response({"detail": "You do not have permission to edit the company profile."},
                            status=status.HTTP_403_FORBIDDEN)
        serializer = CompanySerializer(request.user.company, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)


class InternalCompanyView(APIView):
    """Company identity for other services (e.g. Sales prints it on invoices)."""

    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = []

    def get(self, request, company_id):
        if not _service_secret_ok(request):
            return Response({"detail": "Forbidden"}, status=status.HTTP_403_FORBIDDEN)
        company = Company.objects.filter(pk=company_id).first()
        if company is None:
            return Response({"detail": "Company not found."}, status=status.HTTP_404_NOT_FOUND)
        return Response(CompanySerializer(company).data)
