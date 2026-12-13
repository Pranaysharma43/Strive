"""SMS delivery. Uses Twilio when credentials are configured, otherwise prints to the console (DEBUG only)."""
import logging

from django.conf import settings
from requests import RequestException
from twilio.base.exceptions import TwilioException
from twilio.http.http_client import TwilioHttpClient
from twilio.rest import Client

from config.logging_utils import mask_mobile

from .exceptions import SMSError

logger = logging.getLogger(__name__)
dev_logger = logging.getLogger("dev_sms")

TIMEOUT_SECONDS = 10


def send_sms(to: str, body: str) -> None:
    """Send one SMS. Raises SMSError if it could not be handed to the provider."""
    if not (settings.TWILIO_ACCOUNT_SID and settings.TWILIO_AUTH_TOKEN and settings.TWILIO_FROM_NUMBER):
        if not settings.DEBUG:
            logger.error("SMS not sent: Twilio is not configured")
            raise SMSError()
        dev_logger.info("[SMS console backend] to=%s body=%s", to, body)
        return

    client = Client(
        settings.TWILIO_ACCOUNT_SID,
        settings.TWILIO_AUTH_TOKEN,
        http_client=TwilioHttpClient(timeout=TIMEOUT_SECONDS),
    )
    try:
        client.messages.create(to=to, from_=settings.TWILIO_FROM_NUMBER, body=body)
    except (TwilioException, RequestException) as exc:
        # The exception text can contain the full number, so log only the codes.
        logger.error(
            "Twilio SMS failed to=%s error=%s status=%s code=%s",
            mask_mobile(to), type(exc).__name__, getattr(exc, "status", None), getattr(exc, "code", None),
        )
        raise SMSError() from exc
    logger.info("SMS sent to=%s", mask_mobile(to))
