from django.contrib.auth.base_user import AbstractBaseUser, BaseUserManager
from django.contrib.auth.models import PermissionsMixin
from django.core.validators import RegexValidator
from django.db import models
from django.utils import timezone

mobile_validator = RegexValidator(
    regex=r"^\+91[6-9]\d{9}$",
    message="Enter a valid Indian mobile number, e.g. +919876543210.",
)


def normalize_mobile(value: str) -> str:
    """Accept 10-digit, 91XXXXXXXXXX or +91XXXXXXXXXX and return E.164 (+91...)."""
    digits = "".join(ch for ch in (value or "") if ch.isdigit())
    if len(digits) == 10:
        digits = "91" + digits
    return "+" + digits if digits else ""


class UserManager(BaseUserManager):
    use_in_migrations = True

    def _create_user(self, email, mobile, password, **extra):
        if not email:
            raise ValueError("Email is required")
        if not mobile:
            raise ValueError("Mobile is required")
        user = self.model(
            email=self.normalize_email(email).lower(),
            mobile=normalize_mobile(mobile),
            **extra,
        )
        user.set_password(password)
        user.full_clean(exclude=["password"])
        user.save(using=self._db)
        return user

    def create_user(self, email, mobile, password=None, **extra):
        extra.setdefault("is_staff", False)
        extra.setdefault("is_superuser", False)
        return self._create_user(email, mobile, password, **extra)

    def create_superuser(self, email, mobile, password=None, **extra):
        extra.update(is_staff=True, is_superuser=True, is_mobile_verified=True)
        return self._create_user(email, mobile, password, **extra)


class User(AbstractBaseUser, PermissionsMixin):
    """A couple's account (one login per couple)."""

    email = models.EmailField(unique=True)
    mobile = models.CharField(max_length=13, unique=True, validators=[mobile_validator])
    full_name = models.CharField(max_length=150)
    is_mobile_verified = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False)
    date_joined = models.DateTimeField(default=timezone.now)

    objects = UserManager()

    USERNAME_FIELD = "email"
    EMAIL_FIELD = "email"
    REQUIRED_FIELDS = ["mobile", "full_name"]

    def __str__(self):
        return self.email


class OTPCode(models.Model):
    class Purpose(models.TextChoices):
        VERIFY_MOBILE = "verify_mobile", "Verify mobile"
        LOGIN = "login", "Login"
        RESET_PASSWORD = "reset_password", "Reset password"

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="otp_codes")
    purpose = models.CharField(max_length=20, choices=Purpose.choices)
    code_hash = models.CharField(max_length=128)
    attempts = models.PositiveSmallIntegerField(default=0)
    is_used = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()

    class Meta:
        indexes = [models.Index(fields=["user", "purpose", "-created_at"])]
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.user_id}:{self.purpose}"
