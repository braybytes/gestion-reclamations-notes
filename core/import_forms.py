from django import forms

from academics.models import AcademicYear
from academics.services import get_current_year
from core.forms import I18nFormMixin
from core.i18n import t_lazy


class ImportUploadForm(I18nFormMixin, forms.Form):
    file = forms.FileField()

    def __init__(self, *args, kind: str, **kwargs):
        super().__init__(*args, **kwargs)
        self.kind = kind
        self.fields["file"].label = t_lazy("imports.fields.file")
        self.fields["file"].help_text = t_lazy("imports.fields.file_help")
        self.fields["file"].widget.attrs["accept"] = ".csv,text/csv"
        self.fields["file"].error_messages["empty"] = t_lazy("imports.errors.empty")
        if kind == "grades":
            self.fields["academic_year"] = forms.ModelChoiceField(
                queryset=AcademicYear.objects.all(),
                label=t_lazy("grades.fields.academic_year"),
                empty_label=None,
                initial=getattr(get_current_year(), "pk", None),
                error_messages={
                    "required": t_lazy("validation.required"),
                    "invalid_choice": t_lazy("validation.invalid_choice"),
                },
            )
            self.fields["academic_year"].widget.attrs["class"] = "field-input"
            self.fields["update_existing"] = forms.BooleanField(
                required=False, label=t_lazy("imports.fields.update_existing")
            )

    def options(self) -> dict:
        if self.kind != "grades":
            return {}
        return {
            "academic_year": self.cleaned_data["academic_year"].pk,
            "update_existing": self.cleaned_data["update_existing"],
        }
