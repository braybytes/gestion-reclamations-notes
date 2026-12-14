"""Admin forms for the academic structure."""

from django import forms

from core.forms import DateInput, I18nFormMixin
from core.i18n import t_lazy

from .models import (
    CURSUS_SEMESTERS,
    LEVELS,
    SUBJECT_NUMBERS,
    AcademicYear,
    Program,
    Subject,
    Term,
    level_for_semester,
    validate_year_terms,
)


class AcademicYearForm(I18nFormMixin, forms.ModelForm):
    mono_fields = ("label",)

    class Meta:
        model = AcademicYear
        fields = ["label", "start_date", "end_date"]
        widgets = {"start_date": DateInput(), "end_date": DateInput()}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["label"].label = t_lazy("academics.year.fields.label")
        self.fields["label"].help_text = t_lazy("academics.year.fields.label_help")
        self.fields["start_date"].label = t_lazy("academics.year.fields.start_date")
        self.fields["end_date"].label = t_lazy("academics.year.fields.end_date")


class TermForm(I18nFormMixin, forms.ModelForm):
    """One of the two semesters, embedded in the year form (prefix ``s1`` / ``s2``)."""

    class Meta:
        model = Term
        fields = ["start_date", "end_date", "claim_start", "claim_end"]
        widgets = {name: DateInput() for name in fields}

    def __init__(self, *args, rank: int, **kwargs):
        super().__init__(*args, prefix=f"s{rank}", **kwargs)
        self.instance.rank = rank
        self.rank = rank
        self.fields["start_date"].label = t_lazy("academics.term.fields.start_date")
        self.fields["end_date"].label = t_lazy("academics.term.fields.end_date")
        self.fields["claim_start"].label = t_lazy("academics.term.fields.claim_start")
        self.fields["claim_end"].label = t_lazy("academics.term.fields.claim_end")
        self.fields["claim_end"].help_text = t_lazy("academics.term.fields.claim_end_help")


class YearWithTermsForm:
    """The year and exactly two terms, validated and saved together."""

    def __init__(self, data=None, instance: AcademicYear | None = None):
        self.instance = instance
        terms = {term.rank: term for term in instance.terms.all()} if instance else {}
        self.year_form = AcademicYearForm(data, instance=instance)
        self.term_forms = [TermForm(data, rank=rank, instance=terms.get(rank)) for rank in (1, 2)]
        self.cross_errors: list[str] = []

    def is_valid(self) -> bool:
        valid = self.year_form.is_valid()
        valid = all([form.is_valid() for form in self.term_forms]) and valid
        if not valid:
            return False
        first, second = (form.instance for form in self.term_forms)
        errors = validate_year_terms(self.year_form.instance, first, second)
        for message in errors.get("year", []):
            self.year_form.add_error(None, message)
        for key, form in (("first", self.term_forms[0]), ("second", self.term_forms[1])):
            for message in errors.get(key, []):
                form.add_error(None, message)
        return not errors

    @property
    def has_errors(self) -> bool:
        return bool(self.year_form.errors or any(form.errors for form in self.term_forms))


class ProgramForm(I18nFormMixin, forms.ModelForm):
    mono_fields = ("code",)

    class Meta:
        model = Program
        fields = ["code", "name"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["code"].label = t_lazy("academics.program.fields.code")
        self.fields["code"].help_text = t_lazy("academics.program.fields.code_help")
        self.fields["code"].widget.attrs.update({"autocapitalize": "characters", "maxlength": 5})
        self.fields["name"].label = t_lazy("academics.program.fields.name")

    def clean_code(self):
        return (self.cleaned_data.get("code") or "").strip().upper()


def _choices(values, key):
    return [(n, t_lazy(key, n=n)) for n in values]


class SubjectForm(I18nFormMixin, forms.ModelForm):
    """Asks for program, cursus semester and number; the level is derived."""

    cursus_semester = forms.TypedChoiceField(coerce=int)
    number = forms.TypedChoiceField(coerce=int)

    class Meta:
        model = Subject
        fields = ["program", "cursus_semester", "number", "title"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["program"].label = t_lazy("academics.subject.fields.program")
        self.fields["program"].empty_label = t_lazy("common.select_placeholder")
        self.fields["cursus_semester"].label = t_lazy("academics.subject.fields.cursus_semester")
        self.fields["cursus_semester"].choices = _choices(
            CURSUS_SEMESTERS, "academics.subject.semester_option"
        )
        self.fields["cursus_semester"].help_text = t_lazy(
            "academics.subject.fields.cursus_semester_help"
        )
        self.fields["number"].label = t_lazy("academics.subject.fields.number")
        self.fields["number"].choices = [(n, n) for n in SUBJECT_NUMBERS]
        self.fields["title"].label = t_lazy("academics.subject.fields.title")

    def clean(self):
        cleaned = super().clean()
        semester = cleaned.get("cursus_semester")
        if semester:
            self.instance.level = level_for_semester(semester)
        return cleaned


class SubjectFilterForm(I18nFormMixin, forms.Form):
    program = forms.ModelChoiceField(queryset=Program.objects.all(), required=False)
    level = forms.TypedChoiceField(coerce=int, required=False, empty_value=None)
    cursus_semester = forms.TypedChoiceField(coerce=int, required=False, empty_value=None)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["program"].label = t_lazy("academics.subject.fields.program")
        self.fields["program"].empty_label = t_lazy("academics.subject.filters.all")
        self.fields["level"].label = t_lazy("academics.subject.fields.level")
        self.fields["level"].choices = [("", t_lazy("academics.subject.filters.all"))] + _choices(
            LEVELS, "academics.subject.level_option"
        )
        self.fields["cursus_semester"].label = t_lazy("academics.subject.fields.cursus_semester")
        self.fields["cursus_semester"].choices = [
            ("", t_lazy("academics.subject.filters.all"))
        ] + _choices(CURSUS_SEMESTERS, "academics.subject.semester_option")

    def filter(self, queryset):
        if not self.is_valid():
            return queryset
        data = self.cleaned_data
        if data.get("program"):
            queryset = queryset.filter(program=data["program"])
        if data.get("level"):
            queryset = queryset.filter(level=data["level"])
        if data.get("cursus_semester"):
            queryset = queryset.filter(cursus_semester=data["cursus_semester"])
        return queryset
