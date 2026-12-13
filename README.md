# Strive – Wedding Goal Registry Platform

Couples create a wedding page with goals; guests contribute towards them.
Django REST API in `backend/`. The React frontend comes later.

**Status:** EPIC-01 (couple authentication and onboarding) backend is done.

## Setup

Needs Python 3.12 and PostgreSQL 16 with an empty `strive` database
(or run `docker compose up -d db`, where user, password and database are all `strive`).

```powershell
cd backend
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env             # then set SECRET_KEY and DATABASE_URL
python manage.py migrate
python manage.py createsuperuser   # optional, for /admin/
python manage.py runserver
```

- API docs (Swagger): http://127.0.0.1:8000/api/docs/
- Admin: http://127.0.0.1:8000/admin/

The settings are explained in `backend/.env.example`.

## Response format

Every endpoint returns JSON with the same five keys:

```json
{
  "success": true,
  "code": "ok",
  "message": "Logged in.",
  "data": { "user": {}, "tokens": { "refresh": "...", "access": "..." } },
  "errors": null
}
```

```json
{
  "success": false,
  "code": "validation_error",
  "message": "Please check the submitted data.",
  "data": null,
  "errors": { "email": ["An account with this email already exists."] }
}
```

- `code` is stable: branch on it in the client. `message` is for people and may change.
- `errors` is only set for `validation_error`. Keys are field names, or `non_field_errors`.
- The HTTP status is still meaningful.
- The `X-Request-ID` header matches the ID in the logs.

| Code | HTTP | Meaning |
|---|---|---|
| `ok` | 2xx | Success |
| `validation_error` | 400 | Bad input, see `errors` |
| `parse_error` | 400 | Body is not valid JSON |
| `otp_invalid` | 400 | Wrong or expired OTP |
| `otp_attempts_exceeded` | 400 | Too many wrong tries, request a new code |
| `mobile_already_verified` | 400 | Nothing to verify |
| `invalid_refresh_token` | 400 | Logout with a bad refresh token |
| `invalid_credentials` | 401 | Wrong email/mobile or password |
| `not_authenticated` | 401 | No access token sent |
| `token_not_valid` | 401 | Token expired or revoked: refresh it or log in again |
| `permission_denied` | 403 | Not allowed |
| `not_found` | 404 | Unknown URL or object |
| `method_not_allowed` | 405 | Wrong HTTP method |
| `otp_cooldown` | 429 | OTP requested again too soon |
| `throttled` | 429 | Too many requests from this IP |
| `server_error` | 500 | Unexpected error, see the logs |
| `sms_failed` | 503 | SMS could not be sent |

## Auth endpoints

All are under `/api/auth/`. Send `Authorization: Bearer <access token>` where login is needed.

| Story | Method and path | Login needed | Body |
|---|---|---|---|
| US-001 | `POST register/` | No | `full_name`, `email`, `mobile`, `password` |
| US-002 | `POST mobile/verify/send/` | Yes | – |
| US-002 | `POST mobile/verify/` | Yes | `code` |
| US-003 | `POST login/` | No | `identifier` (email or mobile), `password` |
| US-003 | `POST login/otp/send/` | No | `mobile` |
| US-003 | `POST login/otp/` | No | `mobile`, `code` |
| US-004 | `POST password/reset/request/` | No | `mobile` |
| US-004 | `POST password/reset/confirm/` | No | `mobile`, `code`, `new_password` |
| US-005 | `POST logout/` | Yes | `refresh` |
| – | `POST token/refresh/` | No | `refresh` |
| – | `GET me/` | Yes | – |

In development, OTPs are printed in the terminal and `0000` is accepted for any OTP.

## Code structure

```
backend/
  config/            settings, URLs, logging
  apps/common/       shared by every app
    responses.py     response format and ApiResponse
    renderers.py     wraps successful responses
    exceptions.py    turns every error into the response format
    views.py         BaseAPIView, PublicAPIView
    schema.py        documents the format in Swagger
  apps/accounts/     EPIC-01
    views.py         HTTP only
    serializers.py   input validation and output shapes
    services.py      business logic
    otp.py, sms.py   OTP rules, Twilio
    exceptions.py    account errors
    permissions.py   IsMobileVerified, for registry endpoints
```

### Adding an endpoint

1. Put the logic in `services.py`. For errors, raise an `APIException` subclass with its own `default_code`.
2. Subclass `BaseAPIView` (or `PublicAPIView` if no login is needed) and set `serializer_class`.
3. Return data with `ApiResponse(data, "Message.")`. Don't build the response format by hand, and don't
   catch service errors in views.
4. Add `@extend_schema(summary=..., responses=...)`. The response format is added to Swagger automatically.

```python
class WeddingCreateView(BaseAPIView):
    permission_classes = [IsAuthenticated, IsMobileVerified]
    serializer_class = WeddingInputSerializer

    @extend_schema(summary="Create wedding", responses={201: WeddingSerializer})
    def post(self, request):
        wedding = services.create_wedding(request.user, **self.get_validated_data())
        return ApiResponse(WeddingSerializer(wedding).data, "Wedding created.", status=201)
```

## Logs

Written to the terminal and `backend/logs/strive.log`. Never log passwords, tokens, OTPs or request bodies.
