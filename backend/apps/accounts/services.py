"""Account business logic. Views validate input and call these; nothing here knows about HTTP requests."""
import logging

from django.contrib.auth import password_validation
from django.contrib.auth.models import update_last_login
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework.exceptions import ValidationError
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken
from rest_framework_simplejwt.tokens import RefreshToken

from .exceptions import InvalidCredentials, InvalidRefreshToken, MobileAlreadyVerified, OTPInvalid, SMSError
from .models import OTPCode, User, normalize_mobile
from .otp import issue_otp, verify_otp

logger = logging.getLogger(__name__)


def validate_new_password(password, user=None, field="password") -> None:
    """Apply AUTH_PASSWORD_VALIDATORS and report problems against ``field``."""
    try:
        password_validation.validate_password(password, user)
    except DjangoValidationError as exc:
        raise ValidationError({field: exc.messages}) from exc


def start_session(user, method: str) -> dict:
    """Log the user in: returns the user and a new access/refresh token pair."""
    refresh = RefreshToken.for_user(user)
    update_last_login(None, user)
    logger.info("Login succeeded user=%s method=%s", user.pk, method)
    return {"user": user, "tokens": {"refresh": str(refresh), "access": str(refresh.access_token)}}


# --- US-001: registration ---

def register(**fields) -> tuple[dict, bool]:
    """Create an account and send the verification OTP. Returns (session, whether the SMS was sent)."""
    user = User.objects.create_user(**fields)
    logger.info("Account registered user=%s", user.pk)
    try:
        issue_otp(user, OTPCode.Purpose.VERIFY_MOBILE)
        sms_sent = True
    except SMSError:  # the account is still valid; the user can ask for another code
        sms_sent = False
    return start_session(user, method="register"), sms_sent


# --- US-002: mobile verification ---

def send_mobile_verification(user) -> None:
    if user.is_mobile_verified:
        raise MobileAlreadyVerified()
    issue_otp(user, OTPCode.Purpose.VERIFY_MOBILE)


def verify_mobile(user, code: str) -> User:
    verify_otp(user, OTPCode.Purpose.VERIFY_MOBILE, code)
    user.is_mobile_verified = True
    user.save(update_fields=["is_mobile_verified"])
    return user


# --- US-003: login ---

def login_with_password(identifier: str, password: str) -> dict:
    """``identifier`` is an email address or a mobile number."""
    identifier = identifier.strip()
    if "@" in identifier:
        user = User.objects.filter(email__iexact=identifier).first()
    else:
        user = User.objects.filter(mobile=normalize_mobile(identifier)).first()

    if user is None:
        User().set_password(password)  # take as long as a real check, so timing reveals nothing
    if user is None or not user.check_password(password) or not user.is_active:
        # Never log the identifier: people sometimes type their password into it.
        logger.warning("Password login failed user=%s", user.pk if user else "unknown")
        raise InvalidCredentials()
    return start_session(user, method="password")


def _login_otp_user(mobile):
    return User.objects.filter(mobile=mobile, is_active=True, is_mobile_verified=True).first()


def send_login_otp(mobile: str) -> None:
    """Does nothing for unknown or unverified numbers."""
    if user := _login_otp_user(mobile):
        issue_otp(user, OTPCode.Purpose.LOGIN)


def login_with_otp(mobile: str, code: str) -> dict:
    user = _login_otp_user(mobile)
    if user is None:
        raise OTPInvalid()
    verify_otp(user, OTPCode.Purpose.LOGIN, code)
    return start_session(user, method="otp")


# --- US-004: password reset ---

def send_password_reset_otp(mobile: str) -> None:
    """Does nothing for unknown numbers."""
    if user := User.objects.filter(mobile=mobile, is_active=True).first():
        issue_otp(user, OTPCode.Purpose.RESET_PASSWORD)


def reset_password(mobile: str, code: str, new_password: str) -> None:
    """Set a new password and revoke every refresh token."""
    user = User.objects.filter(mobile=mobile, is_active=True).first()
    if user is None:
        raise OTPInvalid()

    def apply():
        validate_new_password(new_password, user, field="new_password")
        user.set_password(new_password)
        user.is_mobile_verified = True  # receiving the code proves they own the number
        user.save(update_fields=["password", "is_mobile_verified"])
        revoke_all_sessions(user)

    verify_otp(user, OTPCode.Purpose.RESET_PASSWORD, code, before_consume=apply)
    logger.info("Password reset, all sessions revoked user=%s", user.pk)


# --- US-005: logout ---

def revoke_all_sessions(user) -> None:
    tokens = OutstandingToken.objects.filter(user=user, blacklistedtoken__isnull=True)
    BlacklistedToken.objects.bulk_create([BlacklistedToken(token=t) for t in tokens], ignore_conflicts=True)


def logout(user, refresh: str) -> None:
    try:
        token = RefreshToken(refresh)
    except TokenError as exc:
        raise InvalidRefreshToken() from exc
    if str(token["user_id"]) != str(user.pk):
        raise InvalidRefreshToken()
    token.blacklist()
    logger.info("Logout user=%s", user.pk)
