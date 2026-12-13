"""OTP generation and verification."""
import logging
import secrets
from datetime import timedelta

from django.conf import settings
from django.contrib.auth.hashers import check_password, make_password
from django.utils import timezone

from .models import OTPCode
from .sms import send_sms

logger = logging.getLogger(__name__)


class OTPError(Exception):
    pass


MESSAGES = {
    OTPCode.Purpose.VERIFY_MOBILE: "Your Strive verification code is {code}. Valid for {minutes} minutes.",
    OTPCode.Purpose.LOGIN: "Your Strive login code is {code}. Valid for {minutes} minutes.",
    OTPCode.Purpose.RESET_PASSWORD: "Your Strive password reset code is {code}. Valid for {minutes} minutes.",
}


def issue_otp(user, purpose) -> None:
    now = timezone.now()
    last = OTPCode.objects.filter(user=user, purpose=purpose).first()
    if last and (now - last.created_at).total_seconds() < settings.OTP_RESEND_COOLDOWN_SECONDS:
        logger.warning("OTP cooldown hit user=%s purpose=%s", user.pk, purpose)
        raise OTPError("Please wait before requesting another code.")

    # Invalidate any earlier unused codes for this purpose.
    OTPCode.objects.filter(user=user, purpose=purpose, is_used=False).update(is_used=True)

    code = "".join(secrets.choice("0123456789") for _ in range(settings.OTP_LENGTH))
    OTPCode.objects.create(
        user=user,
        purpose=purpose,
        code_hash=make_password(code),
        expires_at=now + timedelta(minutes=settings.OTP_TTL_MINUTES),
    )
    logger.info("OTP issued user=%s purpose=%s", user.pk, purpose)
    send_sms(user.mobile, MESSAGES[purpose].format(code=code, minutes=settings.OTP_TTL_MINUTES))


def verify_otp(user, purpose, code: str) -> None:
    if settings.DEBUG and settings.OTP_DEV_BYPASS_CODE and code == settings.OTP_DEV_BYPASS_CODE:
        OTPCode.objects.filter(user=user, purpose=purpose, is_used=False).update(is_used=True)
        logger.warning("OTP dev bypass used user=%s purpose=%s", user.pk, purpose)
        return
    otp = OTPCode.objects.filter(user=user, purpose=purpose, is_used=False).first()
    if not otp or otp.expires_at < timezone.now():
        logger.warning("OTP missing or expired user=%s purpose=%s", user.pk, purpose)
        raise OTPError("Code is invalid or has expired.")
    if otp.attempts >= settings.OTP_MAX_ATTEMPTS:
        logger.warning("OTP attempts exhausted user=%s purpose=%s", user.pk, purpose)
        raise OTPError("Too many attempts. Please request a new code.")
    otp.attempts += 1
    if not check_password(code, otp.code_hash):
        otp.save(update_fields=["attempts"])
        logger.warning("OTP incorrect user=%s purpose=%s attempt=%s", user.pk, purpose, otp.attempts)
        raise OTPError("Code is invalid or has expired.")
    otp.is_used = True
    otp.save(update_fields=["attempts", "is_used"])
    logger.info("OTP verified user=%s purpose=%s", user.pk, purpose)
