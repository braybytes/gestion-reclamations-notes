"""Admin screens for grades (students see theirs in the claims app)."""

from django.contrib import messages
from django.shortcuts import redirect, render
from django.urls import reverse_lazy
from django.views import View
from django.views.generic import DeleteView, ListView, UpdateView

from academics.services import get_current_year
from core.i18n import t
from core.views_mixins import AdminOnlyMixin, HtmxPartialMixin, ProtectedDeleteMixin

from .forms import GradeCreateForm, GradeFilterForm, GradeUpdateForm
from .models import Grade


def _grades():
    return Grade.objects.select_related(
        "student__user", "student__program", "subject__program", "academic_year"
    )


class GradeListView(AdminOnlyMixin, HtmxPartialMixin, ListView):
    template_name = "grades/grade_list.html"
    partial_template_name = "grades/partials/grade_table.html"
    context_object_name = "grades"
    paginate_by = 50
    nav_section = "grades"

    def get_queryset(self):
        data = self.request.GET.copy()
        current = get_current_year()
        if not data and current:
            data["academic_year"] = str(current.pk)
        self.filter_form = GradeFilterForm(data or None)
        queryset = _grades().order_by(
            "student__user__identifier", "subject__cursus_semester", "subject__number"
        )
        return self.filter_form.filter(queryset)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["filter_form"] = self.filter_form
        context["is_filtered"] = bool(self.request.GET)
        return context


class GradeCreateView(AdminOnlyMixin, View):
    template_name = "grades/grade_form.html"

    def get(self, request):
        return render(
            request, self.template_name, {"form": GradeCreateForm(), "nav_section": "grades"}
        )

    def post(self, request):
        form = GradeCreateForm(request.POST)
        if form.is_valid():
            grade = form.save()
            messages.success(
                request,
                t(
                    "grades.messages.created",
                    code=grade.subject.code,
                    matricule=grade.student.matricule,
                ),
            )
            return redirect("grades:grade_create")
        return render(request, self.template_name, {"form": form, "nav_section": "grades"})


class GradeUpdateView(AdminOnlyMixin, UpdateView):
    form_class = GradeUpdateForm
    template_name = "grades/grade_update.html"
    nav_section = "grades"
    success_url = reverse_lazy("grades:grade_list")

    def get_queryset(self):
        return _grades()

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["history"] = self.object.history.select_related("history_user").order_by(
            "-history_date"
        )[:20]
        return context

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(
            self.request,
            t(
                "grades.messages.updated",
                code=self.object.subject.code,
                matricule=self.object.student.matricule,
            ),
        )
        return response


class GradeDeleteView(AdminOnlyMixin, ProtectedDeleteMixin, DeleteView):
    template_name = "academics/confirm_delete.html"
    success_url = reverse_lazy("grades:grade_list")
    nav_section = "grades"
    protected_message_key = "grades.messages.protected"

    def get_queryset(self):
        return _grades()
