"""Account errors. Raise them anywhere below a view; the exception handler builds the response."""
from rest_framework import status
from rest_framework.exceptions import APIException


class InvalidCredentials(APIException):
    status_code = status.HTTP_401_UNAUTHORIZED
    default_detail = "Invalid credentials."
    default_code = "invalid_credentials"


class OTPInvalid(APIException):
    status_code = status.HTTP_400_BAD_REQUEST
    default_detail = "Code is invalid or has expired."
    default_code = "otp_invalid"


class OTPAttemptsExceeded(APIException):
    status_code = status.HTTP_400_BAD_REQUEST
    default_detail = "Too many attempts. Please request a new code."
    default_code = "otp_attempts_exceeded"


class OTPCooldown(APIException):
    status_code = status.HTTP_429_TOO_MANY_REQUESTS
    default_detail = "Please wait before requesting another code."
    default_code = "otp_cooldown"


class MobileAlreadyVerified(APIException):
    status_code = status.HTTP_400_BAD_REQUEST
    default_detail = "Mobile already verified."
    default_code = "mobile_already_verified"


class InvalidRefreshToken(APIException):
    status_code = status.HTTP_400_BAD_REQUEST
    default_detail = "Invalid refresh token."
    default_code = "invalid_refresh_token"


class SMSError(APIException):
    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    default_detail = "Could not send the SMS. Please try again."
    default_code = "sms_failed"
