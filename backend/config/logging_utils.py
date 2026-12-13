"""Request logging. Never log request bodies, headers or query strings: they can hold secrets."""
import logging
import time
import uuid
from contextvars import ContextVar

logger = logging.getLogger("apps.requests")

_request_id = ContextVar("request_id", default="-")


class RequestIDFilter(logging.Filter):
    """Adds request_id to every record so all lines of one request can be found together."""

    def filter(self, record):
        record.request_id = _request_id.get()
        return True


class RequestLoggingMiddleware:
    """Logs one line per request and returns its ID in the X-Request-ID header."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request_id = uuid.uuid4().hex[:12]
        token = _request_id.set(request_id)
        start = time.monotonic()
        try:
            response = self.get_response(request)
            user = getattr(request, "user", None)
            status = response.status_code
            level = logging.ERROR if status >= 500 else logging.WARNING if status >= 400 else logging.INFO
            logger.log(
                level,
                "%s %s %s %.0fms user=%s",
                request.method,
                request.path,
                status,
                (time.monotonic() - start) * 1000,
                getattr(user, "pk", None) or "-",
            )
            response["X-Request-ID"] = request_id
            return response
        finally:
            _request_id.reset(token)


def mask_mobile(mobile: str) -> str:
    return "*" * max(len(mobile) - 4, 0) + mobile[-4:]
