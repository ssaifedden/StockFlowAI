from django.db import IntegrityError, transaction
from rest_framework import status
from rest_framework.authtoken.models import Token
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from .models import Role, User, UserRole
from .permissions import HasRolePermission
from .serializers import CreateUserSerializer, LoginSerializer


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
        users = User.objects.filter(
            company_id=request.user.company_id
        ).values(
            "id",
            "email",
            "full_name",
            "is_active",
            "company_id",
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
