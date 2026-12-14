"""Shared view mixins for the administration screens."""

from django.contrib import messages
from django.db.models import ProtectedError
from django.shortcuts import redirect

from accounts.mixins import RoleRequiredMixin
from accounts.models import User
from core.i18n import t


class AdminOnlyMixin(RoleRequiredMixin):
    allowed_roles = (User.Role.ADMIN,)
    nav_section = ""

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["nav_section"] = self.nav_section
        return context


class StudentOnlyMixin(RoleRequiredMixin):
    allowed_roles = (User.Role.STUDENT,)
    nav_section = ""

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["nav_section"] = self.nav_section
        return context


class HtmxPartialMixin:
    """Return only the table fragment to HTMX filter requests."""

    partial_template_name = ""

    def get_template_names(self):
        if self.request.headers.get("HX-Request") and self.partial_template_name:
            return [self.partial_template_name]
        return super().get_template_names()


class ProtectedDeleteMixin:
    """Refuse deletion with a clear message when PROTECT relations exist."""

    protected_message_key = "common.delete.protected"
    deleted_message_key = "common.delete.success"

    def form_valid(self, form):
        obj = self.get_object()
        try:
            obj.delete()
        except ProtectedError as exc:
            messages.error(
                self.request,
                t(self.protected_message_key, name=str(obj), count=len(exc.protected_objects)),
            )
            return redirect(self.get_success_url())
        messages.success(self.request, t(self.deleted_message_key, name=str(obj)))
        return redirect(self.get_success_url())
