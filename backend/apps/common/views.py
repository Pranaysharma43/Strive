from rest_framework.permissions import AllowAny
from rest_framework.views import APIView


class BaseAPIView(APIView):
    """Set ``serializer_class`` to validate the request body; it also documents the body in Swagger."""

    serializer_class = None

    def get_validated_data(self):
        serializer = self.serializer_class(data=self.request.data, context={"request": self.request})
        serializer.is_valid(raise_exception=True)
        return serializer.validated_data


class PublicAPIView(BaseAPIView):
    """No login needed. Ignores the Authorization header, so an expired token cannot block a login."""

    authentication_classes = []
    permission_classes = [AllowAny]
