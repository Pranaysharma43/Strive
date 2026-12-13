import logging

from django.contrib.auth import password_validation
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import generics, status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken
from rest_framework_simplejwt.tokens import RefreshToken

from . import serializers as s
from .models import OTPCode, User
from .otp import OTPError, issue_otp, verify_otp
from .sms import SMSError

logger = logging.getLogger(__name__)


def tokens_for(user):
    refresh = RefreshToken.for_user(user)
    return {"refresh": str(refresh), "access": str(refresh.access_token)}


def auth_response(user, code=status.HTTP_200_OK):
    user.last_login = timezone.now()
    user.save(update_fields=["last_login"])
    return Response({"user": s.UserSerializer(user).data, "tokens": tokens_for(user)}, status=code)


def send_otp_or_error(user, purpose):
    try:
        issue_otp(user, purpose)
    except OTPError as e:
        return Response({"detail": str(e)}, status=status.HTTP_429_TOO_MANY_REQUESTS)
    except SMSError as e:
        return Response({"detail": str(e)}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
    return None


GENERIC_SENT = {"detail": "If the account exists, a code has been sent."}


class RegisterView(APIView):
    """US-001: register with email + mobile. Sends a mobile verification OTP."""

    permission_classes = [AllowAny]

    @extend_schema(request=s.RegisterSerializer)
    def post(self, request):
        ser = s.RegisterSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        user = ser.save()
        logger.info("Account registered user=%s", user.pk)
        send_otp_or_error(user, OTPCode.Purpose.VERIFY_MOBILE)  # user can resend if this fails
        return auth_response(user, status.HTTP_201_CREATED)


class MobileVerifySendView(APIView):
    """US-002: (re)send mobile verification OTP."""

    @extend_schema(request=None)
    def post(self, request):
        if request.user.is_mobile_verified:
            return Response({"detail": "Mobile already verified."}, status=status.HTTP_400_BAD_REQUEST)
        return send_otp_or_error(request.user, OTPCode.Purpose.VERIFY_MOBILE) or Response(
            {"detail": "Code sent."}
        )


class MobileVerifyView(APIView):
    """US-002: confirm mobile verification OTP."""

    @extend_schema(request=s.OTPCodeSerializer)
    def post(self, request):
        ser = s.OTPCodeSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        try:
            verify_otp(request.user, OTPCode.Purpose.VERIFY_MOBILE, ser.validated_data["code"])
        except OTPError as e:
            return Response({"detail": str(e)}, status=status.HTTP_400_BAD_REQUEST)
        request.user.is_mobile_verified = True
        request.user.save(update_fields=["is_mobile_verified"])
        return Response(s.UserSerializer(request.user).data)


class LoginView(APIView):
    """US-003: login with email or mobile + password."""

    permission_classes = [AllowAny]

    @extend_schema(request=s.LoginSerializer)
    def post(self, request):
        ser = s.LoginSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        user = ser.validated_data["user"]
        logger.info("Login succeeded user=%s method=password", user.pk)
        return auth_response(user)


def _verified_user(mobile):
    return User.objects.filter(mobile=mobile, is_active=True, is_mobile_verified=True).first()


class LoginOTPSendView(APIView):
    """US-003: request a login OTP (verified mobiles only)."""

    permission_classes = [AllowAny]

    @extend_schema(request=s.MobileSerializer)
    def post(self, request):
        ser = s.MobileSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        user = _verified_user(ser.validated_data["mobile"])
        if user:
            err = send_otp_or_error(user, OTPCode.Purpose.LOGIN)
            if err:
                return err
        return Response(GENERIC_SENT)


class LoginOTPView(APIView):
    """US-003: login with mobile + OTP."""

    permission_classes = [AllowAny]

    @extend_schema(request=s.MobileOTPSerializer)
    def post(self, request):
        ser = s.MobileOTPSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        user = _verified_user(ser.validated_data["mobile"])
        try:
            if not user:
                raise OTPError("Code is invalid or has expired.")
            verify_otp(user, OTPCode.Purpose.LOGIN, ser.validated_data["code"])
        except OTPError as e:
            return Response({"detail": str(e)}, status=status.HTTP_400_BAD_REQUEST)
        logger.info("Login succeeded user=%s method=otp", user.pk)
        return auth_response(user)


class PasswordResetRequestView(APIView):
    """US-004: send password reset OTP by SMS."""

    permission_classes = [AllowAny]

    @extend_schema(request=s.MobileSerializer)
    def post(self, request):
        ser = s.MobileSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        user = User.objects.filter(mobile=ser.validated_data["mobile"], is_active=True).first()
        if user:
            err = send_otp_or_error(user, OTPCode.Purpose.RESET_PASSWORD)
            if err:
                return err
        return Response(GENERIC_SENT)


class PasswordResetConfirmView(APIView):
    """US-004: set a new password using the OTP. Revokes all existing sessions."""

    permission_classes = [AllowAny]

    @extend_schema(request=s.PasswordResetConfirmSerializer)
    def post(self, request):
        ser = s.PasswordResetConfirmSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        data = ser.validated_data
        user = User.objects.filter(mobile=data["mobile"], is_active=True).first()
        try:
            if not user:
                raise OTPError("Code is invalid or has expired.")
            verify_otp(user, OTPCode.Purpose.RESET_PASSWORD, data["code"])
        except OTPError as e:
            return Response({"detail": str(e)}, status=status.HTTP_400_BAD_REQUEST)
        password_validation.validate_password(data["new_password"], user)
        user.set_password(data["new_password"])
        # Receiving the SMS code proves mobile ownership.
        user.is_mobile_verified = True
        user.save(update_fields=["password", "is_mobile_verified"])
        for token in OutstandingToken.objects.filter(user=user):
            BlacklistedToken.objects.get_or_create(token=token)
        logger.info("Password reset, all sessions revoked user=%s", user.pk)
        return Response({"detail": "Password has been reset. Please log in."})


class LogoutView(APIView):
    """US-005: logout by blacklisting the refresh token."""

    @extend_schema(request=s.LogoutSerializer)
    def post(self, request):
        ser = s.LogoutSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        try:
            token = RefreshToken(ser.validated_data["refresh"])
            if token["user_id"] != str(request.user.id) and token["user_id"] != request.user.id:
                raise TokenError("Token does not belong to user")
            token.blacklist()
        except TokenError:
            return Response({"detail": "Invalid token."}, status=status.HTTP_400_BAD_REQUEST)
        logger.info("Logout user=%s", request.user.pk)
        return Response(status=status.HTTP_205_RESET_CONTENT)


class MeView(generics.RetrieveAPIView):
    serializer_class = s.UserSerializer
    permission_classes = [IsAuthenticated]

    def get_object(self):
        return self.request.user
