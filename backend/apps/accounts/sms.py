"""SMS delivery. Uses Twilio when credentials are configured, otherwise logs to console."""
import logging

from django.conf import settings

logger = logging.getLogger(__name__)


class SMSError(Exception):
    pass


def send_sms(to: str, body: str) -> None:
    if not (settings.TWILIO_ACCOUNT_SID and settings.TWILIO_AUTH_TOKEN and settings.TWILIO_FROM_NUMBER):
        logger.warning("[SMS console backend] to=%s body=%s", to, body)
        return
    from twilio.base.exceptions import TwilioException
    from twilio.rest import Client

    try:
        Client(settings.TWILIO_ACCOUNT_SID, settings.TWILIO_AUTH_TOKEN).messages.create(
            to=to, from_=settings.TWILIO_FROM_NUMBER, body=body
        )
    except TwilioException as exc:
        logger.exception("Twilio SMS failed")
        raise SMSError("Could not send SMS") from exc
