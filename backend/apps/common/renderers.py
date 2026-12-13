from rest_framework.renderers import JSONRenderer

from .responses import envelope


class EnvelopeJSONRenderer(JSONRenderer):
    """Wraps successful responses in the standard envelope, so views return only their data.

    Errors arrive already wrapped by ``apps.common.exceptions.exception_handler``.
    """

    def render(self, data, accepted_media_type=None, renderer_context=None):
        response = (renderer_context or {}).get("response")
        if response is not None and response.status_code == 204:
            return b""
        if response is not None and not response.exception:
            data = envelope(
                success=True, code="ok", message=getattr(response, "message", "Success."), data=data
            )
        return super().render(data, accepted_media_type, renderer_context)
