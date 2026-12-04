import hmac

from django.conf import settings
from django.db import transaction
from django.db.models import Q
from rest_framework import status
from rest_framework.authtoken.models import Token
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from .models import Role, User, UserRole
from .permissions import HasPermissionCode, user_role_names
from .serializers import CreateUserSerializer, LoginSerializer


class HealthView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request):
        return Response({"service": "auth-service", "status": "ok"})


class LoginView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "login"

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

    def post(self, request):
        if getattr(request.auth, "delete", None):
            request.auth.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class MeView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response({
            "id": request.user.id,
            "email": request.user.email,
            "full_name": request.user.full_name,
            "company_id": request.user.company_id,
            "roles": user_role_names(request.user),
        })


class IntrospectView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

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
        permission_codes = list(
            UserRole.objects.filter(user=user)
            .values_list("role__permission_assignments__permission__code", flat=True)
            .distinct()
        )
        return Response({
            "active": True,
            "user": {
                "id": user.id,
                "email": user.email,
                "full_name": user.full_name,
                "company_id": user.company_id,
                "roles": roles,
                "permissions": [code for code in permission_codes if code],
            },
        })


class UsersListView(APIView):
    permission_classes = [IsAuthenticated, HasPermissionCode]
    required_permission = "MANAGE_USERS"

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
