from django.db import IntegrityError, transaction
from django.db.models import OuterRef, Subquery
from rest_framework import status
from rest_framework.authtoken.models import Token
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from .models import Role, User, UserRole
from .permissions import HasRolePermission
from .serializers import CreateUserSerializer, LoginSerializer, UpdateUserSerializer


class LoginView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "login"

    def post(self, request):
        serializer = LoginSerializer(
            data=request.data,
            context={"request": request},
        )
        serializer.is_valid(raise_exception=True)
        user = serializer.validated_data["user"]

        # Lock the account row so concurrent logins cannot race while
        # deleting/creating the user's single active token.
        with transaction.atomic(using="default"):
            try:
                locked_user = (
                    User.objects.using("default")
                    .select_for_update()
                    .get(pk=user.pk)
                )
            except User.DoesNotExist:
                return Response(
                    {"detail": "Invalid email or password."},
                    status=status.HTTP_401_UNAUTHORIZED,
                )

            # The account may have been disabled after credential validation.
            if not locked_user.is_active:
                return Response(
                    {"detail": "Invalid email or password."},
                    status=status.HTTP_401_UNAUTHORIZED,
                )

            Token.objects.using("default").filter(user=locked_user).delete()
            token = Token.objects.using("default").create(user=locked_user)

        return Response(
            {
                "message": "Login successful",
                "token": token.key,
                "user": {
                    "id": locked_user.id,
                    "email": locked_user.email,
                    "full_name": locked_user.full_name,
                    "company_id": locked_user.company_id,
                },
            },
            status=status.HTTP_200_OK,
        )


class LogoutView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        # TokenAuthentication places the authenticated token on the request.
        if hasattr(request.auth, "delete"):
            request.auth.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class ProtectedView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(
            {
                "message": "Access granted!",
                "user": request.user.email,
            }
        )


class ProductsTestView(APIView):
    permission_classes = [IsAuthenticated, HasRolePermission]
    required_permission = "VIEW_PRODUCTS"

    def get(self, request):
        return Response(
            {
                "message": "You have permission to view products!",
                "user": request.user.email,
                "permission": self.required_permission,
            }
        )


class ManageProductsTestView(APIView):
    permission_classes = [IsAuthenticated, HasRolePermission]
    required_permission = "MANAGE_PRODUCTS"

    def get(self, request):
        return Response(
            {
                "message": "You can manage products!",
                "user": request.user.email,
                "permission": self.required_permission,
            }
        )


class UsersListView(APIView):
    permission_classes = [IsAuthenticated, HasRolePermission]
    required_permission = "MANAGE_USERS"

    def get(self, request):
        primary_role = (
            UserRole.objects.filter(user_id=OuterRef("pk"))
            .order_by("role_id")
            .values("role__name")[:1]
        )
        users = User.objects.filter(
            company_id=request.user.company_id
        ).annotate(
            role=Subquery(primary_role)
        ).values(
            "id",
            "email",
            "full_name",
            "is_active",
            "company_id",
            "role",
        )
        return Response({"users": list(users)})


class CreateUserView(APIView):
    permission_classes = [IsAuthenticated, HasRolePermission]
    required_permission = "MANAGE_USERS"

    def post(self, request):
        serializer = CreateUserSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        try:
            role = Role.objects.get(name=data["role"])
        except Role.DoesNotExist:
            return Response(
                {"role": "Selected role does not exist."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        is_admin = UserRole.objects.filter(
            user=request.user,
            role__name="ADMIN",
        ).exists()

        # Only an ADMIN may assign ADMIN or MANAGER roles.
        if data["role"] in ["ADMIN", "MANAGER"] and not is_admin:
            return Response(
                {"detail": "You are not allowed to assign this role."},
                status=status.HTTP_403_FORBIDDEN,
            )

        try:
            with transaction.atomic(using="default"):
                user = User.objects.create_user(
                    email=data["email"],
                    password=data["password"],
                    full_name=data["full_name"],
                    company=request.user.company,
                )
                UserRole.objects.create(user=user, role=role)
        except IntegrityError:
            return Response(
                {
                    "detail": (
                        "Could not create user. A database constraint "
                        "was violated."
                    )
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        return Response(
            {
                "message": "User created successfully",
                "user": {
                    "id": user.id,
                    "email": user.email,
                    "full_name": user.full_name,
                    "role": role.name,
                },
            },
            status=status.HTTP_201_CREATED,
        )



class UpdateUserView(APIView):
    permission_classes = [IsAuthenticated, HasRolePermission]
    required_permission = "MANAGE_USERS"

    def patch(self, request, user_id):
        # Scope the lookup to the caller's company to prevent cross-company
        # account discovery or modification.
        user = User.objects.filter(
            pk=user_id,
            company_id=request.user.company_id,
        ).first()
        if user is None:
            return Response(
                {"detail": "User not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        serializer = UpdateUserSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        actor_is_admin = UserRole.objects.filter(
            user=request.user,
            role__name__iexact="ADMIN",
        ).exists()
        target_roles = list(
            UserRole.objects.filter(user=user).values_list(
                "role__name",
                flat=True,
            )
        )
        target_is_privileged = any(
            role_name.upper() in {"ADMIN", "MANAGER"}
            for role_name in target_roles
        )

        if user.pk == request.user.pk:
            if data.get("is_active") is False or "role" in data:
                return Response(
                    {"detail": "You cannot deactivate yourself or change your own role."},
                    status=status.HTTP_403_FORBIDDEN,
                )

        if not actor_is_admin:
            if data.get("role") in {"ADMIN", "MANAGER"}:
                return Response(
                    {"detail": "Only an ADMIN may assign ADMIN or MANAGER roles."},
                    status=status.HTTP_403_FORBIDDEN,
                )
            if target_is_privileged and (
                "role" in data or "is_active" in data
            ):
                return Response(
                    {"detail": "Only an ADMIN may change a privileged user's role or status."},
                    status=status.HTTP_403_FORBIDDEN,
                )

        selected_role = None
        if "role" in data:
            selected_role = (
                Role.objects.filter(name__iexact=data["role"])
                .order_by("id")
                .first()
            )
            if selected_role is None:
                return Response(
                    {"role": "Selected role does not exist."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

        updated_fields = []
        with transaction.atomic(using="default"):
            if "full_name" in data:
                user.full_name = data["full_name"]
                updated_fields.append("full_name")

            if "is_active" in data:
                user.is_active = data["is_active"]
                updated_fields.append("is_active")

            if updated_fields:
                user.save(using="default", update_fields=updated_fields)

            if selected_role is not None:
                # The account creation contract assigns one primary role.
                # Replace its previous assignments rather than accumulating
                # conflicting role levels.
                UserRole.objects.filter(user=user).delete()
                UserRole.objects.create(user=user, role=selected_role)

            # Revoke existing API tokens immediately when an account is
            # deactivated so an already-issued token cannot remain usable.
            if data.get("is_active") is False:
                Token.objects.using("default").filter(user=user).delete()

        current_role = (
            UserRole.objects.filter(user=user)
            .values_list("role__name", flat=True)
            .first()
        )
        return Response(
            {
                "message": "User updated successfully.",
                "user": {
                    "id": user.id,
                    "email": user.email,
                    "full_name": user.full_name,
                    "is_active": user.is_active,
                    "company_id": user.company_id,
                    "role": current_role,
                },
            },
            status=status.HTTP_200_OK,
        )
