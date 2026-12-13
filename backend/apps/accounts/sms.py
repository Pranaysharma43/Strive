"""SMS delivery. Uses Twilio when credentials are configured, otherwise prints to the console (DEBUG only)."""
import logging

from django.conf import settings

from config.logging_utils import mask_mobile

logger = logging.getLogger(__name__)
dev_logger = logging.getLogger("dev_sms")


class SMSError(Exception):
    pass


def send_sms(to: str, body: str) -> None:
    if not (settings.TWILIO_ACCOUNT_SID and settings.TWILIO_AUTH_TOKEN and settings.TWILIO_FROM_NUMBER):
        if not settings.DEBUG:
            logger.error("SMS not sent: Twilio is not configured")
            raise SMSError("Could not send SMS")
        dev_logger.info("[SMS console backend] to=%s body=%s", to, body)
        return
    from twilio.base.exceptions import TwilioException
    from twilio.rest import Client

    try:
        Client(settings.TWILIO_ACCOUNT_SID, settings.TWILIO_AUTH_TOKEN).messages.create(
            to=to, from_=settings.TWILIO_FROM_NUMBER, body=body
        )
    except TwilioException as exc:
        # Twilio's message text can contain the full number, so log only the codes.
        logger.error(
            "Twilio SMS failed to=%s error=%s status=%s code=%s",
            mask_mobile(to), type(exc).__name__, getattr(exc, "status", None), getattr(exc, "code", None),
        )
        raise SMSError("Could not send SMS") from exc
    logger.info("SMS sent to=%s", mask_mobile(to))
