"""The one JSON shape used by every API response.

    {"success": bool, "code": str, "message": str, "data": any, "errors": object | null}
"""
from rest_framework.response import Response


def envelope(*, success, code, message, data=None, errors=None) -> dict:
    return {"success": success, "code": code, "message": message, "data": data, "errors": errors}


class ApiResponse(Response):
    """A successful response with a custom message.

    A plain DRF ``Response`` (e.g. from generic views) is wrapped too, with a default message.
    """

    def __init__(self, data=None, message="Success.", **kwargs):
        super().__init__(data, **kwargs)
        self.message = message
