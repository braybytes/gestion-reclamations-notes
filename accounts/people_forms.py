"""Admin forms for students and administrators."""

import re

from django import forms
from django.core.exceptions import ValidationError
from django.db.models import Q

from academics.models import Program
from core.forms import I18nFormMixin
from core.i18n import t, t_lazy

from .models import LEVEL_CHOICES, MATRICULE_PATTERN, Student, User


def _level_choices(empty=None):
    choices = [(n, t_lazy("academics.subject.level_option", n=n)) for n, _ in LEVEL_CHOICES]
    return ([("", empty)] if empty is not None else []) + choices


def clean_matricule_value(value: str) -> str:
    matricule = (value or "").strip().upper()
    if not re.match(MATRICULE_PATTERN, matricule):
        raise ValidationError(t("people.errors.matricule_format"))
    if User.objects.filter(identifier__iexact=matricule).exists():
        raise ValidationError(t("people.errors.identifier_taken"))
    return matricule


class StudentProfileForm(I18nFormMixin, forms.ModelForm):
    level = forms.TypedChoiceField(coerce=int)

    class Meta:
        model = Student
        fields = ["last_name", "first_name", "program", "level"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["last_name"].label = t_lazy("people.fields.last_name")
        self.fields["first_name"].label = t_lazy("people.fields.first_name")
        self.fields["program"].label = t_lazy("people.fields.program")
        self.fields["program"].empty_label = t_lazy("common.select_placeholder")
        self.fields["level"].label = t_lazy("people.fields.level")
        self.fields["level"].choices = _level_choices()


class StudentCreateForm(StudentProfileForm):
    matricule = forms.CharField(max_length=20)
    mono_fields = ("matricule",)

    field_order = ["matricule", "last_name", "first_name", "program", "level"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["matricule"].label = t_lazy("people.fields.matricule")
        self.fields["matricule"].help_text = t_lazy("people.fields.matricule_help")
        self.fields["matricule"].widget.attrs.update(
            {"autocapitalize": "characters", "spellcheck": "false", "class": "field-input code"}
        )
        self.order_fields(self.field_order)

    def clean_matricule(self):
        return clean_matricule_value(self.cleaned_data.get("matricule"))


class AdminCreateForm(I18nFormMixin, forms.Form):
    email = forms.EmailField(max_length=150)
    mono_fields = ("email",)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["email"].label = t_lazy("people.fields.email")
        self.fields["email"].help_text = t_lazy("people.fields.email_help")
        self.fields["email"].error_messages["invalid"] = t_lazy("people.errors.email_invalid")

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if User.objects.filter(identifier__iexact=email).exists():
            raise ValidationError(t("people.errors.identifier_taken"))
        return email


class StudentFilterForm(I18nFormMixin, forms.Form):
    q = forms.CharField(required=False, max_length=100)
    program = forms.ModelChoiceField(queryset=Program.objects.all(), required=False)
    level = forms.TypedChoiceField(coerce=int, required=False, empty_value=None)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["q"].label = t_lazy("people.filters.search")
        self.fields["q"].widget.attrs["placeholder"] = t_lazy("people.filters.search_placeholder")
        self.fields["q"].widget.input_type = "search"
        self.fields["program"].label = t_lazy("people.fields.program")
        self.fields["program"].empty_label = t_lazy("academics.subject.filters.all")
        self.fields["level"].label = t_lazy("people.fields.level")
        self.fields["level"].choices = _level_choices(t_lazy("academics.subject.filters.all"))

    def filter(self, queryset):
        if not self.is_valid():
            return queryset
        data = self.cleaned_data
        if data.get("q"):
            q = data["q"].strip()
            queryset = queryset.filter(
                Q(user__identifier__icontains=q)
                | Q(last_name__icontains=q)
                | Q(first_name__icontains=q)
            )
        if data.get("program"):
            queryset = queryset.filter(program=data["program"])
        if data.get("level"):
            queryset = queryset.filter(level=data["level"])
        return queryset
