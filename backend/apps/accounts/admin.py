from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

from .models import OTPCode, User


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    ordering = ["-date_joined"]
    list_display = ["email", "mobile", "full_name", "is_mobile_verified", "is_active", "date_joined"]
    list_filter = ["is_mobile_verified", "is_active", "is_staff"]
    search_fields = ["email", "mobile", "full_name"]
    fieldsets = (
        (None, {"fields": ("email", "mobile", "password")}),
        ("Profile", {"fields": ("full_name", "is_mobile_verified")}),
        ("Permissions", {"fields": ("is_active", "is_staff", "is_superuser", "groups", "user_permissions")}),
        ("Dates", {"fields": ("last_login", "date_joined")}),
    )
    add_fieldsets = ((None, {"classes": ("wide",), "fields": ("email", "mobile", "full_name", "password1", "password2")}),)


@admin.register(OTPCode)
class OTPCodeAdmin(admin.ModelAdmin):
    list_display = ["user", "purpose", "created_at", "expires_at", "attempts", "is_used"]
    list_filter = ["purpose", "is_used"]
    readonly_fields = ["code_hash"]
