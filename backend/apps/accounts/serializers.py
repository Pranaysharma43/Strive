import logging

from django.contrib.auth import password_validation
from django.db.models import Q
from rest_framework import serializers

from .models import User, mobile_validator, normalize_mobile

logger = logging.getLogger(__name__)


class MobileField(serializers.CharField):
    def to_internal_value(self, data):
        value = normalize_mobile(super().to_internal_value(data))
        mobile_validator(value)
        return value


class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ["id", "email", "mobile", "full_name", "is_mobile_verified", "date_joined"]
        read_only_fields = fields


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
        password_validation.validate_password(
            attrs["password"], User(email=attrs["email"], full_name=attrs["full_name"])
        )
        return attrs

    def create(self, validated_data):
        return User.objects.create_user(**validated_data)


class LoginSerializer(serializers.Serializer):
    identifier = serializers.CharField(help_text="Email or mobile number")
    password = serializers.CharField(write_only=True)

    def validate(self, attrs):
        ident = attrs["identifier"].strip()
        user = User.objects.filter(Q(email__iexact=ident) | Q(mobile=normalize_mobile(ident))).first()
        if not user or not user.is_active or not user.check_password(attrs["password"]):
            # Never log the identifier: people sometimes type their password into it.
            logger.warning("Password login failed user=%s", user.pk if user else "unknown")
            raise serializers.ValidationError("Invalid credentials.")
        attrs["user"] = user
        return attrs


class OTPCodeSerializer(serializers.Serializer):
    code = serializers.RegexField(r"^\d{4,8}$")


class MobileSerializer(serializers.Serializer):
    mobile = MobileField()


class MobileOTPSerializer(MobileSerializer, OTPCodeSerializer):
    pass


class PasswordResetConfirmSerializer(MobileOTPSerializer):
    new_password = serializers.CharField(write_only=True)


class LogoutSerializer(serializers.Serializer):
    refresh = serializers.CharField()
