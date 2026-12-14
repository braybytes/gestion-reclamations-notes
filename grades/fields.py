"""Form field for grades: accepts "12,5" and "12.5", displays in the reader's language."""

from decimal import Decimal

from django import forms
from django.core.exceptions import ValidationError

from core.i18n import format_number, t
from core.numbers import DecimalParseError, parse_decimal

from .models import MAX_GRADE, MIN_GRADE


def parse_grade(raw) -> Decimal:
    """Parse and range-check a grade, raising ValidationError with a translated message."""
    try:
        value = parse_decimal(raw)
    except DecimalParseError as exc:
        raise ValidationError(t(f"grades.errors.{exc.code}"), code=exc.code) from exc
    if not (MIN_GRADE <= value <= MAX_GRADE):
        raise ValidationError(t("grades.errors.range"), code="range")
    return value


class GradeValueField(forms.CharField):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.widget.attrs.update({"inputmode": "decimal", "autocomplete": "off", "maxlength": 6})

    def prepare_value(self, value):
        if isinstance(value, Decimal):
            return format_number(value, 2)
        return value

    def to_python(self, value):
        value = super().to_python(value)
        if value in self.empty_values:
            return None
        return parse_grade(value)
