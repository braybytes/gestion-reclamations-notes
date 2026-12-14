"""Form helpers that route every user-facing string through the JSON i18n layer."""

from django import forms

from core.i18n import t_lazy


class I18nFormMixin:
    """Replace Django's built-in (gettext) field messages with JSON translations.

    Also applies the design-system classes: every widget gets ``field-input``;
    fields listed in ``mono_fields`` are rendered in IBM Plex Mono (identifiers, codes).
    """

    field_error_keys = {
        "required": "validation.required",
        "invalid": "validation.invalid",
        "invalid_choice": "validation.invalid_choice",
        "max_length": "validation.max_length",
        "min_value": "validation.out_of_range",
        "max_value": "validation.out_of_range",
    }
    mono_fields: tuple[str, ...] = ()

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name, field in self.fields.items():
            for code, key in self.field_error_keys.items():
                field.error_messages[code] = t_lazy(key)
            css = "field-input code" if name in self.mono_fields else "field-input"
            field.widget.attrs["class"] = css


class DateInput(forms.DateInput):
    """Native date picker; ISO value so the browser can pre-fill it."""

    input_type = "date"

    def __init__(self, attrs=None):
        super().__init__(attrs=attrs, format="%Y-%m-%d")
