"""Session-based authentication views (no JWT, no email)."""

from django.contrib import messages
from django.contrib.auth import update_session_auth_hash
from django.contrib.auth import views as auth_views
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render

from core.i18n import t
from core.preferences import LANG_COOKIE, set_preference_cookie

from .forms import LoginForm, PasswordChangeForm


class LoginView(auth_views.LoginView):
    template_name = "accounts/login.html"
    authentication_form = LoginForm
    redirect_authenticated_user = True

    def get_context_data(self, **kwargs):
        from academics.services import get_open_claim_term

        context = super().get_context_data(**kwargs)
        context["open_claim_term"] = get_open_claim_term()
        return context

    def form_valid(self, form):
        response = super().form_valid(form)
        # The profile language wins once signed in; keep the visitor cookie in sync.
        set_preference_cookie(response, LANG_COOKIE, form.get_user().language)
        return response


class LogoutView(auth_views.LogoutView):
    """POST only (Django 5 default)."""

    def post(self, request, *args, **kwargs):
        response = super().post(request, *args, **kwargs)
        messages.success(request, t("auth.logout.success"))
        return response


@login_required
def password_change(request):
    form = PasswordChangeForm(request.user, request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        update_session_auth_hash(request, user)
        messages.success(request, t("auth.password_change.success"))
        return redirect("core:home")
    return render(
        request,
        "accounts/password_change.html",
        {"form": form, "forced": request.user.must_change_password},
    )
