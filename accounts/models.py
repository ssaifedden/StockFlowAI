from django.db import models
from django.contrib.auth.models import AbstractBaseUser, BaseUserManager


# Company Model
class Company(models.Model):
    id = models.BigAutoField(primary_key=True)
    name = models.CharField(max_length=150)
    email = models.EmailField(max_length=150, null=True, blank=True)
    phone = models.CharField(max_length=20, null=True, blank=True)
    address = models.TextField(null=True, blank=True)
    ice = models.CharField(max_length=20, null=True, blank=True)
    created_at = models.DateTimeField()

    class Meta:
        db_table = 'companies'
        managed = False

    def __str__(self):
        return self.name


# Custom User Manager
class UserManager(BaseUserManager):

    def create_user(self, email, password=None, **extra_fields):
        if not email:
            raise ValueError("Email is required")

        if not password:
            raise ValueError("Password is required")

        if not extra_fields.get('company'):
            raise ValueError("Company is required")

        email = self.normalize_email(email)

        user = self.model(email=email, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)

        return user

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields.setdefault('is_staff', True)
        extra_fields.setdefault('is_active', True)

        if extra_fields.get('is_staff') is not True:
            raise ValueError('Superuser must have is_staff=True.')

        return self.create_user(email, password, **extra_fields)


# Custom User Model
class User(AbstractBaseUser):
    company = models.ForeignKey(
        Company,
        on_delete=models.PROTECT,
        related_name='users'
    )

    email = models.EmailField(unique=True)
    full_name = models.CharField(max_length=150)

    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False)

    date_joined = models.DateTimeField(auto_now_add=True)

    objects = UserManager()

    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = ['full_name', 'company_id']

    class Meta:
        db_table = 'auth_users'

    def __str__(self):
        return self.email


# Role Model
class Role(models.Model):
    id = models.BigAutoField(primary_key=True)
    name = models.CharField(max_length=100)
    description = models.TextField(null=True, blank=True)

    class Meta:
        db_table = 'roles'
        managed = False

    def __str__(self):
        return self.name


# Permission Model
class Permission(models.Model):
    id = models.BigAutoField(primary_key=True)
    code = models.CharField(max_length=100)
    description = models.TextField(null=True, blank=True)

    class Meta:
        db_table = 'permissions'
        managed = False

    def __str__(self):
        return self.code


# User Role Model
class UserRole(models.Model):
    pk = models.CompositePrimaryKey('user_id', 'role_id')

    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        db_column='user_id'
    )
    role = models.ForeignKey(
        Role,
        on_delete=models.CASCADE,
        db_column='role_id'
    )
    assigned_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = 'user_roles'
        managed = False


# Role Permission Model
class RolePermission(models.Model):
    pk = models.CompositePrimaryKey('role_id', 'permission_id')

    role = models.ForeignKey(
        Role,
        on_delete=models.CASCADE,
        db_column='role_id'
    )

    permission = models.ForeignKey(
        Permission,
        on_delete=models.CASCADE,
        db_column='permission_id'
    )

   
    class Meta:
        db_table = 'role_permissions'
        managed = False
        unique_together = (('role', 'permission'),)