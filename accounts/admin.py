"""Admin configuration for accounts."""

from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

from core.i18n import t_lazy

from .models import User


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    """Admin interface for custom User model."""

    list_display = ("identifier", "role", "is_active", "must_change_password", "language")
    list_filter = ("role", "is_active", "must_change_password", "language")
    search_fields = ("identifier",)
    ordering = ("identifier",)

    fieldsets = (
        (None, {"fields": ("identifier", "password")}),
        (
            t_lazy("admin_site.fieldsets.role_preferences"),
            {"fields": ("role", "language", "must_change_password")},
        ),
        (
            t_lazy("admin_site.fieldsets.permissions"),
            {"fields": ("is_active", "is_staff", "is_superuser", "groups", "user_permissions")},
        ),
        (t_lazy("admin_site.fieldsets.dates"), {"fields": ("last_login",)}),
    )

    add_fieldsets = (
        (
            None,
            {
                "classes": ("wide",),
                "fields": (
                    "identifier",
                    "role",
                    "language",
                    "must_change_password",
                    "password1",
                    "password2",
                ),
            },
        ),
    )
