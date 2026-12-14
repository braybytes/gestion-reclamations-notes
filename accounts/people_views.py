"""Admin screens: students and administrators."""

from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.cache import add_never_cache_headers
from django.views import View
from django.views.generic import ListView, UpdateView

from core.i18n import t
from core.views_mixins import AdminOnlyMixin, HtmxPartialMixin

from . import services
from .models import Student, User
from .people_forms import AdminCreateForm, StudentCreateForm, StudentFilterForm, StudentProfileForm


def render_credentials(request, *, user, password, back_url, created):
    """The only place a clear password is ever shown; never cached by the browser."""
    response = render(
        request,
        "people/credentials.html",
        {
            "account": user,
            "password": password,
            "back_url": back_url,
            "created": created,
            "nav_section": "students" if user.role == User.Role.STUDENT else "admins",
        },
    )
    add_never_cache_headers(response)
    return response


class StudentListView(AdminOnlyMixin, HtmxPartialMixin, ListView):
    template_name = "people/student_list.html"
    partial_template_name = "people/partials/student_table.html"
    context_object_name = "students"
    paginate_by = 50
    nav_section = "students"

    def get_queryset(self):
        self.filter_form = StudentFilterForm(self.request.GET or None)
        return self.filter_form.filter(Student.objects.select_related("user", "program"))

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["filter_form"] = self.filter_form
        context["is_filtered"] = any(self.request.GET.get(k) for k in self.filter_form.fields)
        return context


class StudentCreateView(AdminOnlyMixin, View):
    template_name = "people/student_form.html"

    def get(self, request):
        return render(
            request, self.template_name, {"form": StudentCreateForm(), "nav_section": "students"}
        )

    def post(self, request):
        form = StudentCreateForm(request.POST)
        if not form.is_valid():
            return render(request, self.template_name, {"form": form, "nav_section": "students"})
        data = form.cleaned_data
        student, password = services.create_student(
            matricule=data["matricule"],
            last_name=data["last_name"],
            first_name=data["first_name"],
            program=data["program"],
            level=data["level"],
        )
        return render_credentials(
            request,
            user=student.user,
            password=password,
            back_url=reverse("people:student_list"),
            created=True,
        )


class StudentUpdateView(AdminOnlyMixin, UpdateView):
    model = Student
    form_class = StudentProfileForm
    template_name = "people/student_form.html"
    nav_section = "students"

    def get_queryset(self):
        return Student.objects.select_related("user", "program")

    def form_valid(self, form):
        form.save()
        messages.success(
            self.request, t("people.messages.student_updated", matricule=self.object.matricule)
        )
        return redirect("people:student_list")


class AccountActionMixin(AdminOnlyMixin, View):
    """POST-only actions on any account (student or admin)."""

    http_method_names = ["post"]

    def get_target(self, pk):
        return get_object_or_404(User, pk=pk)

    def back_url(self, target):
        if target.role == User.Role.STUDENT:
            return reverse("people:student_list")
        return reverse("people:admin_list")


class ResetPasswordView(AccountActionMixin):
    def post(self, request, pk):
        target = self.get_target(pk)
        try:
            password = services.reset_password(actor=request.user, target=target)
        except services.AccountError as exc:
            messages.error(request, exc.messages[0])
            return redirect(self.back_url(target))
        return render_credentials(
            request, user=target, password=password, back_url=self.back_url(target), created=False
        )


class SetActiveView(AccountActionMixin):
    def post(self, request, pk):
        target = self.get_target(pk)
        active = request.POST.get("active") == "1"
        try:
            services.set_active(actor=request.user, target=target, active=active)
        except services.AccountError as exc:
            messages.error(request, exc.messages[0])
        else:
            key = "people.messages.activated" if active else "people.messages.deactivated"
            messages.success(request, t(key, identifier=target.identifier))
        return redirect(self.back_url(target))


class AdminListView(AdminOnlyMixin, ListView):
    template_name = "people/admin_list.html"
    context_object_name = "admins"
    nav_section = "admins"

    def get_queryset(self):
        return User.objects.filter(role=User.Role.ADMIN).order_by("-is_active", "identifier")


class AdminCreateView(AdminOnlyMixin, View):
    template_name = "people/admin_form.html"

    def get(self, request):
        return render(
            request, self.template_name, {"form": AdminCreateForm(), "nav_section": "admins"}
        )

    def post(self, request):
        form = AdminCreateForm(request.POST)
        if not form.is_valid():
            return render(request, self.template_name, {"form": form, "nav_section": "admins"})
        user, password = services.create_admin(email=form.cleaned_data["email"])
        return render_credentials(
            request,
            user=user,
            password=password,
            back_url=reverse("people:admin_list"),
            created=True,
        )
