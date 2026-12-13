"""Request validation and response shapes. Business rules live in services.py."""
from rest_framework import serializers

from .models import User, mobile_validator, normalize_mobile
from .services import validate_new_password


class MobileField(serializers.CharField):
    """Accepts 9876543210, 919876543210 or +919876543210 and returns +919876543210."""

    def __init__(self, **kwargs):
        kwargs.setdefault("help_text", "Indian mobile number, with or without +91")
        super().__init__(**kwargs)

    def to_internal_value(self, data):
        value = normalize_mobile(super().to_internal_value(data))
        mobile_validator(value)
        return value


# --- Requests ---

class RegisterSerializer(serializers.Serializer):
    full_name = serializers.CharField(max_length=150)
    email = serializers.EmailField()
    mobile = MobileField()
    password = serializers.CharField(write_only=True)

    def validate_email(self, value):
        value = value.lower()
        if User.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError("An account with this email already exists.")
        return value

    def validate_mobile(self, value):
        if User.objects.filter(mobile=value).exists():
            raise serializers.ValidationError("An account with this mobile already exists.")
        return value

    def validate(self, attrs):
        validate_new_password(attrs["password"], User(email=attrs["email"], full_name=attrs["full_name"]))
        return attrs


class LoginSerializer(serializers.Serializer):
    identifier = serializers.CharField(help_text="Email address or mobile number")
    password = serializers.CharField(write_only=True)


class MobileSerializer(serializers.Serializer):
    mobile = MobileField()


class OTPCodeSerializer(serializers.Serializer):
    code = serializers.RegexField(r"^\d{4,8}$", help_text="Code received by SMS")


class MobileOTPSerializer(MobileSerializer, OTPCodeSerializer):
    pass


class PasswordResetConfirmSerializer(MobileOTPSerializer):
    new_password = serializers.CharField(write_only=True)


class LogoutSerializer(serializers.Serializer):
    refresh = serializers.CharField(help_text="The refresh token to revoke")


# --- Responses ---

class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ["id", "email", "mobile", "full_name", "is_mobile_verified", "date_joined"]
        read_only_fields = fields


class TokenPairSerializer(serializers.Serializer):
    refresh = serializers.CharField()
    access = serializers.CharField()


class SessionSerializer(serializers.Serializer):
    user = UserSerializer()
    tokens = TokenPairSerializer()
