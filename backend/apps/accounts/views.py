"""HTTP layer for accounts: validate input, call a service, return a response.

Errors are raised by the services and formatted by apps.common.exceptions.exception_handler.
"""
from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework import generics, status
from rest_framework_simplejwt.views import TokenRefreshView as BaseTokenRefreshView

from apps.common.responses import ApiResponse
from apps.common.views import BaseAPIView, PublicAPIView

from . import serializers as s
from . import services

CODE_SENT_IF_EXISTS = "If the account exists, a code has been sent."

# Shared Swagger descriptions
NO_DATA = OpenApiResponse(description="Success, no data")
SEND_OTP_RESPONSES = {
    200: NO_DATA,
    429: OpenApiResponse(description="`otp_cooldown`: a code was sent moments ago"),
    503: OpenApiResponse(description="`sms_failed`: the SMS could not be sent"),
}
BAD_OTP = OpenApiResponse(description="`validation_error`, `otp_invalid` or `otp_attempts_exceeded`")


class RegisterView(PublicAPIView):
    serializer_class = s.RegisterSerializer

    @extend_schema(
        summary="Register a couple",
        description="US-001. Creates the account, logs it in and sends a mobile verification OTP.",
        responses={201: s.SessionSerializer},
    )
    def post(self, request):
        session, sms_sent = services.register(**self.get_validated_data())
        message = (
            "Account created. A verification code has been sent."
            if sms_sent
            else "Account created, but the verification code could not be sent. Please request a new one."
        )
        return ApiResponse(s.SessionSerializer(session).data, message, status=status.HTTP_201_CREATED)


class MobileVerifySendView(BaseAPIView):
    @extend_schema(
        summary="Send mobile verification OTP",
        description="US-002. Sends or resends the code to the logged-in user's mobile.",
        request=None,
        responses={**SEND_OTP_RESPONSES, 400: OpenApiResponse(description="`mobile_already_verified`")},
    )
    def post(self, request):
        services.send_mobile_verification(request.user)
        return ApiResponse(message="Code sent.")


class MobileVerifyView(BaseAPIView):
    serializer_class = s.OTPCodeSerializer

    @extend_schema(
        summary="Verify mobile",
        description="US-002. Confirms the logged-in user's mobile with the OTP.",
        responses={200: s.UserSerializer, 400: BAD_OTP},
    )
    def post(self, request):
        user = services.verify_mobile(request.user, **self.get_validated_data())
        return ApiResponse(s.UserSerializer(user).data, "Mobile verified.")


class LoginView(PublicAPIView):
    serializer_class = s.LoginSerializer

    @extend_schema(
        summary="Log in with password",
        description="US-003. `identifier` is the email address or the mobile number.",
        responses={200: s.SessionSerializer, 401: OpenApiResponse(description="`invalid_credentials`")},
    )
    def post(self, request):
        session = services.login_with_password(**self.get_validated_data())
        return ApiResponse(s.SessionSerializer(session).data, "Logged in.")


class LoginOTPSendView(PublicAPIView):
    serializer_class = s.MobileSerializer

    @extend_schema(
        summary="Send login OTP",
        description="US-003. A code is sent only if the mobile is registered and verified.",
        responses=SEND_OTP_RESPONSES,
    )
    def post(self, request):
        services.send_login_otp(**self.get_validated_data())
        return ApiResponse(message=CODE_SENT_IF_EXISTS)


class LoginOTPView(PublicAPIView):
    serializer_class = s.MobileOTPSerializer

    @extend_schema(
        summary="Log in with OTP",
        description="US-003. Needs a verified mobile.",
        responses={200: s.SessionSerializer, 400: BAD_OTP},
    )
    def post(self, request):
        session = services.login_with_otp(**self.get_validated_data())
        return ApiResponse(s.SessionSerializer(session).data, "Logged in.")


class TokenRefreshView(BaseTokenRefreshView):
    @extend_schema(
        summary="Refresh tokens",
        description=(
            "Returns a new access **and** refresh token. The old refresh token stops working, so store both."
        ),
        responses={
            200: s.TokenPairSerializer,
            401: OpenApiResponse(description="`token_not_valid`: expired or revoked, log in again"),
        },
    )
    def post(self, request, *args, **kwargs):
        return super().post(request, *args, **kwargs)


class PasswordResetRequestView(PublicAPIView):
    serializer_class = s.MobileSerializer

    @extend_schema(
        summary="Send password reset OTP",
        description="US-004. A code is sent only if the mobile is registered.",
        responses=SEND_OTP_RESPONSES,
    )
    def post(self, request):
        services.send_password_reset_otp(**self.get_validated_data())
        return ApiResponse(message=CODE_SENT_IF_EXISTS)


class PasswordResetConfirmView(PublicAPIView):
    serializer_class = s.PasswordResetConfirmSerializer

    @extend_schema(
        summary="Reset password",
        description=(
            "US-004. Sets a new password using the OTP and revokes all refresh tokens. "
            "If the new password is rejected, the same code can be used again."
        ),
        responses={200: NO_DATA, 400: BAD_OTP},
    )
    def post(self, request):
        services.reset_password(**self.get_validated_data())
        return ApiResponse(message="Password has been reset. Please log in.")


class LogoutView(BaseAPIView):
    serializer_class = s.LogoutSerializer

    @extend_schema(
        summary="Log out",
        description=(
            "US-005. Revokes the refresh token. The access token works until it expires, "
            "so the client must discard it."
        ),
        responses={200: NO_DATA, 400: OpenApiResponse(description="`validation_error` or `invalid_refresh_token`")},
    )
    def post(self, request):
        services.logout(request.user, **self.get_validated_data())
        return ApiResponse(message="Logged out.")


@extend_schema(summary="Current user", description="The logged-in user's account.")
class MeView(generics.RetrieveAPIView):
    serializer_class = s.UserSerializer

    def get_object(self):
        return self.request.user
