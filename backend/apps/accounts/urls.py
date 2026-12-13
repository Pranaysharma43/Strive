from django.urls import path
from rest_framework_simplejwt.views import TokenRefreshView

from . import views

app_name = "accounts"

urlpatterns = [
    path("register/", views.RegisterView.as_view(), name="register"),
    path("mobile/verify/send/", views.MobileVerifySendView.as_view(), name="mobile-verify-send"),
    path("mobile/verify/", views.MobileVerifyView.as_view(), name="mobile-verify"),
    path("login/", views.LoginView.as_view(), name="login"),
    path("login/otp/send/", views.LoginOTPSendView.as_view(), name="login-otp-send"),
    path("login/otp/", views.LoginOTPView.as_view(), name="login-otp"),
    path("token/refresh/", TokenRefreshView.as_view(), name="token-refresh"),
    path("password/reset/request/", views.PasswordResetRequestView.as_view(), name="password-reset-request"),
    path("password/reset/confirm/", views.PasswordResetConfirmView.as_view(), name="password-reset-confirm"),
    path("logout/", views.LogoutView.as_view(), name="logout"),
    path("me/", views.MeView.as_view(), name="me"),
]
