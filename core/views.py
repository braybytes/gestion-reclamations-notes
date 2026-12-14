"""Cross-cutting views: home routing, dashboards, preferences, error pages."""

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.template import loader
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST
from django.views.generic import TemplateView

from academics import services as academic_services
from accounts.mixins import RoleRequiredMixin
from accounts.models import User

from . import i18n
from .i18n import normalize_language
from .preferences import (
    LANG_COOKIE,
    THEME_COOKIE,
    normalize_theme,
    resolve_language,
    set_preference_cookie,
)


@login_required
def home(request):
    if request.user.role == User.Role.ADMIN:
        return redirect("core:admin_dashboard")
    return redirect("core:student_dashboard")


class DashboardView(RoleRequiredMixin, TemplateView):
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["now"] = timezone.now()
        context["time_zone"] = settings.TIME_ZONE
        context["sample_grade"] = 12.5
        context["max_grade"] = 20
        context["current_year"] = academic_services.get_current_year()
        context["open_claim_term"] = academic_services.get_open_claim_term()
        return context


class StudentDashboardView(DashboardView):
    allowed_roles = (User.Role.STUDENT,)
    template_name = "core/student_dashboard.html"


class AdminDashboardView(DashboardView):
    allowed_roles = (User.Role.ADMIN,)
    template_name = "core/admin_dashboard.html"


def _redirect_back(request):
    target = request.POST.get("next") or request.headers.get("referer") or "/"
    if not url_has_allowed_host_and_scheme(
        target, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    ):
        target = "/"
    return redirect(target)


@require_POST
def set_language(request):
    lang = normalize_language(request.POST.get("language"))
    response = _redirect_back(request)
    if lang:
        set_preference_cookie(response, LANG_COOKIE, lang)
        if request.user.is_authenticated and request.user.language != lang:
            request.user.language = lang
            request.user.save(update_fields=["language", "updated_at"])
    return response


@require_POST
def set_theme(request):
    theme = normalize_theme(request.POST.get("theme"))
    response = _redirect_back(request)
    if theme:
        set_preference_cookie(response, THEME_COOKIE, theme)
    return response


# --- Error handlers ----------------------------------------------------------


def _activate_request_language(request):
    """Error handlers may run outside the middleware chain: re-resolve the language."""
    i18n.set_language(getattr(request, "lang", None) or resolve_language(request))


def permission_denied(request, exception=None):
    _activate_request_language(request)
    return render(request, "403.html", status=403)


def page_not_found(request, exception=None):
    _activate_request_language(request)
    return render(request, "404.html", status=404)


def server_error(request):
    _activate_request_language(request)
    try:
        return render(request, "500.html", status=500)
    except Exception:  # noqa: BLE001 - last-resort rendering without context processors
        from django.http import HttpResponseServerError

        html = loader.get_template("500.html").render({"minimal": True})
        return HttpResponseServerError(html)


def healthz(request):
    """Liveness probe for the container (also checks the database connection)."""
    from django.db import connection
    from django.http import HttpResponse

    with connection.cursor() as cursor:
        cursor.execute("SELECT 1")
    return HttpResponse("ok", content_type="text/plain")
