from django.contrib.auth.base_user import AbstractBaseUser, BaseUserManager
from django.db import models
from django.utils import timezone


class Company(models.Model):
    name = models.CharField(max_length=150)
    email = models.EmailField(max_length=150, null=True, blank=True)
    phone = models.CharField(max_length=20, null=True, blank=True)
    address = models.TextField(null=True, blank=True)
    ice = models.CharField(max_length=20, null=True, blank=True)
    # Moroccan legal identifiers and invoice details printed on invoices.
    if_number = models.CharField("Identifiant fiscal (IF)", max_length=20, blank=True, default="")
    rc_number = models.CharField("Registre de commerce (RC)", max_length=40, blank=True, default="")
    tp_number = models.CharField("Taxe professionnelle (TP)", max_length=20, blank=True, default="")
    bank_details = models.CharField(max_length=200, blank=True, default="")
    payment_terms = models.CharField(max_length=200, blank=True, default="")
    created_at = models.DateTimeField()

    class Meta:
        db_table = "companies"

    def __str__(self):
        return self.name


class UserManager(BaseUserManager):
    use_in_migrations = True

    def create_user(self, email, password=None, **extra_fields):
        if not email:
            raise ValueError("Email is required")
        if not password:
            raise ValueError("Password is required")
        email = self.normalize_email(email).strip().lower()
        user = self.model(email=email, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_active", True)
        if extra_fields.get("is_staff") is not True:
            raise ValueError("Superuser must have is_staff=True.")
        return self.create_user(email, password, **extra_fields)


class User(AbstractBaseUser):
    company = models.ForeignKey(Company, on_delete=models.PROTECT, related_name="users")
    email = models.EmailField(unique=True)
    full_name = models.CharField(max_length=150)
    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False)
    date_joined = models.DateTimeField(default=timezone.now)

    objects = UserManager()
    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["full_name", "company_id"]

    class Meta:
        db_table = "auth_users"

    def __str__(self):
        return self.email


class Role(models.Model):
    name = models.CharField(max_length=100, unique=True)
    description = models.TextField(null=True, blank=True)

    class Meta:
        db_table = "roles"

    def __str__(self):
        return self.name


class Permission(models.Model):
    code = models.CharField(max_length=100, unique=True)
    description = models.TextField(null=True, blank=True)

    class Meta:
        db_table = "permissions"

    def __str__(self):
        return self.code


class UserRole(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="role_assignments")
    role = models.ForeignKey(Role, on_delete=models.CASCADE, related_name="user_assignments")
    assigned_at = models.DateTimeField(null=True, blank=True, default=timezone.now)

    class Meta:
        db_table = "user_roles"
        constraints = [
            models.UniqueConstraint(fields=["user", "role"], name="uq_auth_user_role")
        ]


class RolePermission(models.Model):
    role = models.ForeignKey(Role, on_delete=models.CASCADE, related_name="permission_assignments")
    permission = models.ForeignKey(Permission, on_delete=models.CASCADE, related_name="role_assignments")

    class Meta:
        db_table = "role_permissions"
        constraints = [
            models.UniqueConstraint(fields=["role", "permission"], name="uq_auth_role_permission")
        ]


class AlertDigest(models.Model):
    """One e-mail digest sent to a company's managers; remembers which alerts it contained."""

    company = models.ForeignKey(Company, on_delete=models.CASCADE, related_name="alert_digests")
    sent_at = models.DateTimeField(default=timezone.now)
    alert_ids = models.JSONField(default=list)
    alert_count = models.PositiveIntegerField(default=0)
    recipients = models.JSONField(default=list)

    class Meta:
        db_table = "alert_digests"
        indexes = [models.Index(fields=["company", "-sent_at"], name="alert_digest_company_sent")]
