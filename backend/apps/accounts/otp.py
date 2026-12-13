"""OTP generation and verification."""
import logging
import secrets
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from django.utils.crypto import constant_time_compare, salted_hmac

from .exceptions import OTPAttemptsExceeded, OTPCooldown, OTPInvalid, SMSError
from .models import OTPCode, User
from .sms import send_sms

logger = logging.getLogger(__name__)

MESSAGES = {
    OTPCode.Purpose.VERIFY_MOBILE: "Your Strive verification code is {code}. Valid for {minutes} minutes.",
    OTPCode.Purpose.LOGIN: "Your Strive login code is {code}. Valid for {minutes} minutes.",
    OTPCode.Purpose.RESET_PASSWORD: "Your Strive password reset code is {code}. Valid for {minutes} minutes.",
}


def _hash(user, purpose, code: str) -> str:
    # Keyed with SECRET_KEY. A slow password hash adds little for a 6-digit code that lives
    # for minutes, and costs over a second per request on a small machine.
    return salted_hmac("accounts.otp", f"{user.pk}:{purpose}:{code}", algorithm="sha256").hexdigest()


def _unused_codes(user, purpose):
    return OTPCode.objects.filter(user=user, purpose=purpose, is_used=False)


def _lock(user) -> None:
    """Serialise OTP work per user, so parallel requests cannot beat the cooldown or attempt limit."""
    User.objects.select_for_update().only("pk").get(pk=user.pk)


def _is_dev_bypass(code: str) -> bool:
    return bool(settings.DEBUG and settings.OTP_DEV_BYPASS_CODE and code == settings.OTP_DEV_BYPASS_CODE)


def issue_otp(user, purpose) -> None:
    """Create a code, replacing earlier ones, and send it. Raises OTPCooldown or SMSError."""
    code = "".join(secrets.choice("0123456789") for _ in range(settings.OTP_LENGTH))

    with transaction.atomic():
        _lock(user)
        now = timezone.now()
        cooldown_start = now - timedelta(seconds=settings.OTP_RESEND_COOLDOWN_SECONDS)
        if OTPCode.objects.filter(user=user, purpose=purpose, created_at__gt=cooldown_start).exists():
            logger.warning("OTP cooldown hit user=%s purpose=%s", user.pk, purpose)
            raise OTPCooldown()
        _unused_codes(user, purpose).update(is_used=True)
        otp = OTPCode.objects.create(
            user=user,
            purpose=purpose,
            code_hash=_hash(user, purpose, code),
            expires_at=now + timedelta(minutes=settings.OTP_TTL_MINUTES),
        )

    # Outside the transaction: never hold a database lock during a network call.
    try:
        send_sms(user.mobile, MESSAGES[purpose].format(code=code, minutes=settings.OTP_TTL_MINUTES))
    except SMSError:
        otp.delete()  # nothing arrived, so let the user retry without waiting
        raise
    logger.info("OTP issued user=%s purpose=%s", user.pk, purpose)


def verify_otp(user, purpose, code: str, before_consume=None) -> None:
    """Check a code and mark it used. Raises OTPInvalid or OTPAttemptsExceeded.

    ``before_consume`` runs once the code is known to be right. If it raises, the code stays
    usable, e.g. so a rejected new password does not cost the user another SMS.
    """
    error = None
    with transaction.atomic():
        _lock(user)
        bypass = _is_dev_bypass(code)
        otp = _unused_codes(user, purpose).first()
        if bypass:
            logger.warning("OTP dev bypass used user=%s purpose=%s", user.pk, purpose)
        elif not otp or otp.expires_at < timezone.now():
            error, reason = OTPInvalid(), "missing or expired"
        elif otp.attempts >= settings.OTP_MAX_ATTEMPTS:
            error, reason = OTPAttemptsExceeded(), "attempts exhausted"
        elif not constant_time_compare(_hash(user, purpose, code), otp.code_hash):
            otp.attempts += 1
            otp.save(update_fields=["attempts"])
            error, reason = OTPInvalid(), f"incorrect, attempt {otp.attempts}"

        if error is None:
            if before_consume:
                before_consume()
            _unused_codes(user, purpose).update(is_used=True)

    # Raised after the commit; raising inside would roll back the attempt count.
    if error:
        logger.warning("OTP rejected (%s) user=%s purpose=%s", reason, user.pk, purpose)
        raise error
    logger.info("OTP verified user=%s purpose=%s", user.pk, purpose)
