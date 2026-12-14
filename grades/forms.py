"""Manual grade entry and list filters."""

from django import forms
from django.core.exceptions import ValidationError

from academics.models import AcademicYear, Program, Subject
from academics.services import get_current_year
from accounts.models import LEVEL_CHOICES, Student
from core.forms import I18nFormMixin
from core.i18n import t, t_lazy

from .fields import GradeValueField
from .models import Grade, check_subject_matches_student


def _subjects():
    return Subject.objects.select_related("program")


class GradeCreateForm(I18nFormMixin, forms.Form):
    matricule = forms.CharField(max_length=20)
    subject = forms.ModelChoiceField(queryset=_subjects())
    academic_year = forms.ModelChoiceField(queryset=AcademicYear.objects.all())
    value = GradeValueField()
    mono_fields = ("matricule", "value")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["matricule"].label = t_lazy("people.fields.matricule")
        self.fields["matricule"].widget.attrs.update(
            {"autocapitalize": "characters", "spellcheck": "false"}
        )
        self.fields["subject"].label = t_lazy("grades.fields.subject")
        self.fields["subject"].empty_label = t_lazy("common.select_placeholder")
        self.fields["academic_year"].label = t_lazy("grades.fields.academic_year")
        self.fields["academic_year"].empty_label = None
        current = get_current_year()
        if current and not self.is_bound:
            self.initial.setdefault("academic_year", current.pk)
        self.fields["value"].label = t_lazy("grades.fields.value")
        self.fields["value"].help_text = t_lazy("grades.fields.value_help")

    def clean_matricule(self):
        matricule = self.cleaned_data["matricule"].strip().upper()
        student = (
            Student.objects.select_related("user", "program")
            .filter(user__identifier__iexact=matricule)
            .first()
        )
        if student is None:
            raise ValidationError(t("grades.errors.unknown_student", matricule=matricule))
        self.student = student
        return matricule

    def clean(self):
        cleaned = super().clean()
        subject, year = cleaned.get("subject"), cleaned.get("academic_year")
        student = getattr(self, "student", None)
        if student and subject:
            try:
                check_subject_matches_student(subject, student)
            except ValidationError as exc:
                self.add_error("subject", exc)
                return cleaned
        if student and subject and year:
            exists = Grade.objects.filter(student=student, subject=subject, academic_year=year)
            if exists.exists():
                self.add_error(None, t("grades.errors.duplicate"))
        return cleaned

    def save(self) -> Grade:
        data = self.cleaned_data
        return Grade.objects.create(
            student=self.student,
            subject=data["subject"],
            academic_year=data["academic_year"],
            value=data["value"],
        )


class GradeUpdateForm(I18nFormMixin, forms.ModelForm):
    value = GradeValueField()
    mono_fields = ("value",)

    class Meta:
        model = Grade
        fields = ["value"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["value"].label = t_lazy("grades.fields.value")
        self.fields["value"].help_text = t_lazy("grades.fields.value_help")


class GradeFilterForm(I18nFormMixin, forms.Form):
    academic_year = forms.ModelChoiceField(queryset=AcademicYear.objects.all(), required=False)
    program = forms.ModelChoiceField(queryset=Program.objects.all(), required=False)
    level = forms.TypedChoiceField(coerce=int, required=False, empty_value=None)
    subject = forms.ModelChoiceField(queryset=_subjects(), required=False)
    matricule = forms.CharField(required=False, max_length=20)
    mono_fields = ("matricule",)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        all_label = t_lazy("academics.subject.filters.all")
        self.fields["academic_year"].label = t_lazy("grades.fields.academic_year")
        self.fields["academic_year"].empty_label = all_label
        self.fields["program"].label = t_lazy("people.fields.program")
        self.fields["program"].empty_label = all_label
        self.fields["level"].label = t_lazy("people.fields.level")
        self.fields["level"].choices = [("", all_label)] + [
            (n, t_lazy("academics.subject.level_option", n=n)) for n, _ in LEVEL_CHOICES
        ]
        self.fields["subject"].label = t_lazy("grades.fields.subject")
        self.fields["subject"].empty_label = all_label
        self.fields["matricule"].label = t_lazy("people.fields.matricule")
        self.fields["matricule"].widget.input_type = "search"

    def filter(self, queryset):
        if not self.is_valid():
            return queryset
        data = self.cleaned_data
        if data.get("academic_year"):
            queryset = queryset.filter(academic_year=data["academic_year"])
        if data.get("program"):
            queryset = queryset.filter(student__program=data["program"])
        if data.get("level"):
            queryset = queryset.filter(subject__level=data["level"])
        if data.get("subject"):
            queryset = queryset.filter(subject=data["subject"])
        if data.get("matricule"):
            queryset = queryset.filter(
                student__user__identifier__icontains=data["matricule"].strip()
            )
        return queryset
