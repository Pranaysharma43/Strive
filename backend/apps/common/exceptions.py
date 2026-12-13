"""Turns every API error into the standard envelope."""
import logging

from django.core.exceptions import ValidationError as DjangoValidationError
from django.http import JsonResponse
from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.serializers import as_serializer_error
from rest_framework.views import exception_handler as drf_exception_handler
from rest_framework.views import set_rollback

from .responses import envelope

logger = logging.getLogger(__name__)


def exception_handler(exc, context):
    """DRF exception handler (see REST_FRAMEWORK["EXCEPTION_HANDLER"])."""
    if isinstance(exc, DjangoValidationError):  # raised by models and password validators
        exc = ValidationError(as_serializer_error(exc))

    response = drf_exception_handler(exc, context)

    if response is None:
        logger.error("Unhandled error in %s", type(context.get("view")).__name__, exc_info=exc)
        set_rollback()
        body = envelope(
            success=False, code="server_error", message="Something went wrong. Please try again later."
        )
        return Response(body, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    if isinstance(exc, ValidationError):
        errors = response.data if isinstance(response.data, dict) else {"non_field_errors": response.data}
        response.data = envelope(
            success=False, code="validation_error", message="Please check the submitted data.", errors=errors
        )
    else:
        detail = response.data["detail"]
        # SimpleJWT puts its code beside the detail; DRF puts it on the detail itself.
        code = response.data.get("code") or getattr(detail, "code", "error")
        response.data = envelope(success=False, code=str(code), message=str(detail))
    return response


def api_not_found(request, *args, **kwargs):
    """JSON 404 for unknown /api/ URLs."""
    body = envelope(success=False, code="not_found", message="This endpoint does not exist.")
    return JsonResponse(body, status=404)
