"""Middleware for enforcing mandatory password change."""

from django.shortcuts import redirect
from django.urls import reverse


class ForcePasswordChangeMiddleware:
    """Redirect authenticated users with `must_change_password=True` to password change."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = getattr(request, "user", None)
        if user and user.is_authenticated and getattr(user, "must_change_password", False):
            allowed_paths = {
                reverse("accounts:password_change"),
                reverse("accounts:logout"),
                reverse("core:set_language"),
                reverse("core:set_theme"),
                reverse("notifications:count"),
            }
            if request.path not in allowed_paths and not request.path.startswith("/static/"):
                return redirect("accounts:password_change")
        return self.get_response(request)
