"""Admin screens for years (with their two terms), programs and subjects."""

from django.contrib import messages
from django.db.models import Count
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse_lazy
from django.views import View
from django.views.generic import CreateView, DeleteView, ListView, UpdateView

from core.i18n import t
from core.views_mixins import AdminOnlyMixin, ProtectedDeleteMixin

from . import services
from .forms import ProgramForm, SubjectFilterForm, SubjectForm, YearWithTermsForm
from .models import AcademicYear, Program, Subject

# --- Academic years ----------------------------------------------------------


class YearListView(AdminOnlyMixin, ListView):
    model = AcademicYear
    template_name = "academics/year_list.html"
    context_object_name = "years"
    nav_section = "years"

    def get_queryset(self):
        return AcademicYear.objects.prefetch_related("terms")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        rows = []
        for year in context["years"]:
            terms = [
                {"term": term, "status": services.claim_window_status(term)}
                for term in year.ordered_terms
            ]
            rows.append({"year": year, "terms": terms})
        context["rows"] = rows
        return context


class YearFormView(AdminOnlyMixin, View):
    template_name = "academics/year_form.html"

    def get_object(self):
        pk = self.kwargs.get("pk")
        return get_object_or_404(AcademicYear, pk=pk) if pk else None

    def render_form(self, form):
        return render(
            self.request,
            self.template_name,
            {"form": form, "object": form.instance, "nav_section": "years"},
        )

    def get(self, request, *args, **kwargs):
        return self.render_form(YearWithTermsForm(instance=self.get_object()))

    def post(self, request, *args, **kwargs):
        instance = self.get_object()
        form = YearWithTermsForm(request.POST, instance=instance)
        if form.is_valid():
            first, second = (term_form.instance for term_form in form.term_forms)
            year = services.save_year_with_terms(form.year_form.instance, first, second)
            key = (
                "academics.year.messages.updated" if instance else "academics.year.messages.created"
            )
            messages.success(request, t(key, label=year.label))
            return redirect("academics:year_list")
        return self.render_form(form)


class YearDeleteView(AdminOnlyMixin, ProtectedDeleteMixin, DeleteView):
    model = AcademicYear
    template_name = "academics/confirm_delete.html"
    success_url = reverse_lazy("academics:year_list")
    nav_section = "years"
    protected_message_key = "academics.year.messages.protected"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["warning_key"] = "academics.year.delete_warning"
        return context


class YearSetCurrentView(AdminOnlyMixin, View):
    http_method_names = ["post"]

    def post(self, request, pk):
        year = get_object_or_404(AcademicYear, pk=pk)
        services.set_current_year(year)
        messages.success(request, t("academics.year.messages.set_current", label=year.label))
        return redirect("academics:year_list")


# --- Programs ----------------------------------------------------------------


class ProgramListView(AdminOnlyMixin, ListView):
    template_name = "academics/program_list.html"
    context_object_name = "programs"
    nav_section = "programs"

    def get_queryset(self):
        return Program.objects.annotate(subject_count=Count("subjects"))


class SuccessMessageFormMixin:
    message_key = ""

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(self.request, t(self.message_key, code=self.object.code))
        return response


class ProgramFormMixin(AdminOnlyMixin, SuccessMessageFormMixin):
    model = Program
    form_class = ProgramForm
    template_name = "academics/program_form.html"
    success_url = reverse_lazy("academics:program_list")
    nav_section = "programs"


class ProgramCreateView(ProgramFormMixin, CreateView):
    message_key = "academics.program.messages.created"


class ProgramUpdateView(ProgramFormMixin, UpdateView):
    message_key = "academics.program.messages.updated"


class ProgramDeleteView(AdminOnlyMixin, ProtectedDeleteMixin, DeleteView):
    model = Program
    template_name = "academics/confirm_delete.html"
    success_url = reverse_lazy("academics:program_list")
    nav_section = "programs"
    protected_message_key = "academics.program.messages.protected"


# --- Subjects ----------------------------------------------------------------


class SubjectListView(AdminOnlyMixin, ListView):
    template_name = "academics/subject_list.html"
    context_object_name = "subjects"
    nav_section = "subjects"

    def get_queryset(self):
        self.filter_form = SubjectFilterForm(self.request.GET or None)
        queryset = Subject.objects.select_related("program")
        return self.filter_form.filter(queryset)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["filter_form"] = self.filter_form
        context["is_filtered"] = any(self.request.GET.get(k) for k in self.filter_form.fields)
        return context

    def get_template_names(self):
        if self.request.headers.get("HX-Request"):
            return ["academics/partials/subject_table.html"]
        return [self.template_name]


class SubjectFormMixin(AdminOnlyMixin, SuccessMessageFormMixin):
    model = Subject
    form_class = SubjectForm
    template_name = "academics/subject_form.html"
    success_url = reverse_lazy("academics:subject_list")
    nav_section = "subjects"


class SubjectCreateView(SubjectFormMixin, CreateView):
    message_key = "academics.subject.messages.created"


class SubjectUpdateView(SubjectFormMixin, UpdateView):
    message_key = "academics.subject.messages.updated"

    def get_queryset(self):
        return Subject.objects.select_related("program")


class SubjectDeleteView(AdminOnlyMixin, ProtectedDeleteMixin, DeleteView):
    model = Subject
    template_name = "academics/confirm_delete.html"
    success_url = reverse_lazy("academics:subject_list")
    nav_section = "subjects"
    protected_message_key = "academics.subject.messages.protected"
