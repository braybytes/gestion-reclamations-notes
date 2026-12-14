from django import forms

from academics.models import CURSUS_SEMESTERS, Program, Subject
from accounts.models import LEVEL_CHOICES
from core.forms import I18nFormMixin
from core.i18n import t_lazy
from grades.fields import GradeValueField

from .files import MAX_FILES, MAX_SIZE
from .models import REASON_MAX, REASON_MIN, Claim
from .services import RESPONSE_MIN


class MultipleFileInput(forms.FileInput):
    allow_multiple_selected = True


class MultipleFileField(forms.FileField):
    def __init__(self, *args, **kwargs):
        kwargs.setdefault("widget", MultipleFileInput())
        super().__init__(*args, **kwargs)

    def clean(self, data, initial=None):
        single = super().clean
        if isinstance(data, (list, tuple)):
            return [single(item, initial) for item in data if item]
        return [single(data, initial)] if data else []


class ClaimForm(I18nFormMixin, forms.Form):
    reason = forms.CharField(
        min_length=REASON_MIN, max_length=REASON_MAX, widget=forms.Textarea(attrs={"rows": 7})
    )
    attachments = MultipleFileField(required=False)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["reason"].label = t_lazy("claims.fields.reason")
        self.fields["reason"].help_text = t_lazy(
            "claims.fields.reason_help", min=REASON_MIN, max=REASON_MAX
        )
        self.fields["reason"].error_messages["min_length"] = t_lazy(
            "claims.errors.reason_length", min=REASON_MIN, max=REASON_MAX
        )
        self.fields["reason"].error_messages["max_length"] = t_lazy(
            "claims.errors.reason_length", min=REASON_MIN, max=REASON_MAX
        )
        self.fields["attachments"].label = t_lazy("claims.fields.attachments")
        self.fields["attachments"].help_text = t_lazy(
            "claims.fields.attachments_help", max=MAX_FILES, max_mb=MAX_SIZE // (1024 * 1024)
        )
        self.fields["attachments"].widget.attrs["accept"] = (
            ".pdf,.jpg,.jpeg,.png,application/pdf,image/jpeg,image/png"
        )


class ResponseMixin(forms.Form):
    response = forms.CharField(
        min_length=RESPONSE_MIN, max_length=2000, widget=forms.Textarea(attrs={"rows": 4})
    )

    def setup_response(self):
        self.fields["response"].label = t_lazy("claims.fields.response")
        self.fields["response"].error_messages["min_length"] = t_lazy(
            "claims.errors.response_length", min=RESPONSE_MIN
        )


class AcceptForm(I18nFormMixin, ResponseMixin):
    new_value = GradeValueField()
    mono_fields = ("new_value",)
    field_order = ["new_value", "response"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, prefix="accept", **kwargs)
        self.setup_response()
        self.fields["new_value"].label = t_lazy("claims.fields.new_value")
        self.fields["new_value"].help_text = t_lazy("grades.fields.value_help")


class RejectForm(I18nFormMixin, ResponseMixin):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, prefix="reject", **kwargs)
        self.setup_response()


class AdminClaimFilterForm(I18nFormMixin, forms.Form):
    status = forms.ChoiceField(required=False)
    cursus_semester = forms.TypedChoiceField(coerce=int, required=False, empty_value=None)
    program = forms.ModelChoiceField(queryset=Program.objects.all(), required=False)
    level = forms.TypedChoiceField(coerce=int, required=False, empty_value=None)
    subject = forms.ModelChoiceField(
        queryset=Subject.objects.select_related("program"), required=False
    )
    q = forms.CharField(required=False, max_length=20)
    mono_fields = ("q",)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        all_label = t_lazy("academics.subject.filters.all")
        self.fields["status"].label = t_lazy("claims.fields.status")
        self.fields["status"].choices = [("", all_label)] + list(Claim.Status.choices)
        self.fields["cursus_semester"].label = t_lazy("academics.subject.fields.cursus_semester")
        self.fields["cursus_semester"].choices = [("", all_label)] + [
            (n, t_lazy("academics.subject.semester_option", n=n)) for n in CURSUS_SEMESTERS
        ]
        self.fields["program"].label = t_lazy("people.fields.program")
        self.fields["program"].empty_label = all_label
        self.fields["level"].label = t_lazy("people.fields.level")
        self.fields["level"].choices = [("", all_label)] + [
            (n, t_lazy("academics.subject.level_option", n=n)) for n, _ in LEVEL_CHOICES
        ]
        self.fields["subject"].label = t_lazy("grades.fields.subject")
        self.fields["subject"].empty_label = all_label
        self.fields["q"].label = t_lazy("people.fields.matricule")
        self.fields["q"].widget.input_type = "search"

    def filter(self, queryset):
        if not self.is_valid():
            return queryset
        data = self.cleaned_data
        if data.get("status"):
            queryset = queryset.filter(status=data["status"])
        if data.get("cursus_semester"):
            queryset = queryset.filter(grade__subject__cursus_semester=data["cursus_semester"])
        if data.get("program"):
            queryset = queryset.filter(grade__student__program=data["program"])
        if data.get("level"):
            queryset = queryset.filter(grade__subject__level=data["level"])
        if data.get("subject"):
            queryset = queryset.filter(grade__subject=data["subject"])
        if data.get("q"):
            queryset = queryset.filter(
                grade__student__user__identifier__icontains=data["q"].strip()
            )
        return queryset
