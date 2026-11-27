from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework.authtoken.models import Token
from rest_framework.permissions import AllowAny, IsAuthenticated

from .serializers import LoginSerializer, CreateUserSerializer
from .permissions import HasRolePermission
from .models import User, Role, UserRole
from django.db import IntegrityError, transaction


from .serializers import LoginSerializer
from django.db import transaction


class LoginView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = LoginSerializer(
            data=request.data,
            context={'request': request}
        )

        if serializer.is_valid():
            user = serializer.validated_data['user']

            token, created = Token.objects.get_or_create(user=user)

            return Response({
                'message': 'Login successful',
                'token': token.key,
                'user': {
                    'id': user.id,
                    'email': user.email,
                    'full_name': user.full_name,
                    'company_id': user.company_id
                }
            }, status=status.HTTP_200_OK)

        return Response(
            serializer.errors,
            status=status.HTTP_400_BAD_REQUEST
        )



class ProtectedView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response({
            "message": "Access granted!",
            "user": request.user.email
        })

class ProductsTestView(APIView):
    permission_classes = [IsAuthenticated, HasRolePermission]

    required_permission = 'VIEW_PRODUCTS'

    def get(self, request):
        return Response({
            'message': 'You have permission to view products!',
            'user': request.user.email,
            'permission': self.required_permission
        })


class ManageProductsTestView(APIView):
    permission_classes = [IsAuthenticated, HasRolePermission]
    required_permission = 'MANAGE_PRODUCTS'

    def get(self, request):
        return Response({
            'message': 'You can manage products!',
            'user': request.user.email,
            'permission': self.required_permission
        })
class UsersListView(APIView):
    permission_classes = [IsAuthenticated, HasRolePermission]
    required_permission = 'MANAGE_USERS'

    def get(self, request):
        users = User.objects.filter(
            company_id=request.user.company_id
        ).values(
            'id',
            'email',
            'full_name',
            'is_active',
            'company_id'
        )

        return Response({
            'users': list(users)
        })

class CreateUserView(APIView):
    permission_classes = [IsAuthenticated, HasRolePermission]
    required_permission = 'MANAGE_USERS'

    def post(self, request):
        serializer = CreateUserSerializer(data=request.data)

        if not serializer.is_valid():
            return Response(
                serializer.errors,
                status=status.HTTP_400_BAD_REQUEST
            )

        data = serializer.validated_data

        # Retrieve the role
        try:
            role = Role.objects.get(name=data['role'])
        except Role.DoesNotExist:
            return Response(
                {"role": "Selected role does not exist."},
                status=status.HTTP_400_BAD_REQUEST
            )

        # Check current user's role
        is_admin = UserRole.objects.filter(
            user=request.user,
            role__name='ADMIN'
        ).exists()

        # Only ADMIN can create ADMIN or MANAGER
        if data['role'] in ['ADMIN', 'MANAGER'] and not is_admin:
            return Response(
                {"detail": "You are not allowed to assign this role."},
                status=status.HTTP_403_FORBIDDEN
            )

        try:
            with transaction.atomic():

                user = User.objects.create_user(
                    email=data['email'],
                    password=data['password'],
                    full_name=data['full_name'],
                    company=request.user.company
                )

                UserRole.objects.create(
                    user=user,
                    role=role
                )

        except IntegrityError:
            return Response(
                {
                    "detail": "Could not create user. A database constraint was violated."
                },
                status=status.HTTP_400_BAD_REQUEST
            )

        return Response({
            'message': 'User created successfully',
            'user': {
                'id': user.id,
                'email': user.email,
                'full_name': user.full_name,
                'role': role.name
            }
        }, status=status.HTTP_201_CREATED)