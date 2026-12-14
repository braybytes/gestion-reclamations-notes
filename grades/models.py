"""Grades out of 20, one per (student, subject, academic year), with full history."""

from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q
from simple_history.models import HistoricalRecords

from core.i18n import t, t_lazy

MIN_GRADE = Decimal("0")
MAX_GRADE = Decimal("20")


class Grade(models.Model):
    student = models.ForeignKey("accounts.Student", on_delete=models.PROTECT, related_name="grades")
    subject = models.ForeignKey(
        "academics.Subject", on_delete=models.PROTECT, related_name="grades"
    )
    academic_year = models.ForeignKey(
        "academics.AcademicYear", on_delete=models.PROTECT, related_name="grades"
    )
    value = models.DecimalField(max_digits=4, decimal_places=2)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    history = HistoricalRecords()

    class Meta:
        ordering = ["academic_year__start_date", "subject__cursus_semester", "subject__number"]
        constraints = [
            models.UniqueConstraint(
                fields=["student", "subject", "academic_year"],
                name="grades_unique_grade",
                violation_error_message=t_lazy("grades.errors.duplicate"),
            ),
            models.CheckConstraint(
                condition=Q(value__gte=MIN_GRADE, value__lte=MAX_GRADE),
                name="grades_value_0_20",
                violation_error_message=t_lazy("grades.errors.range"),
            ),
        ]

    def __str__(self):
        return f"{self.student.matricule} · {self.subject.code} · {self.academic_year}"

    def clean(self):
        if self.value is not None and not (MIN_GRADE <= self.value <= MAX_GRADE):
            raise ValidationError({"value": t("grades.errors.range")})
        if self._state.adding and self.student_id and self.subject_id:
            check_subject_matches_student(self.subject, self.student)


def check_subject_matches_student(subject, student) -> None:
    """At creation, the subject must belong to the student's program and level."""
    if subject.program_id != student.program_id or subject.level != student.level:
        raise ValidationError(
            t("grades.errors.subject_mismatch", code=subject.code, matricule=student.matricule),
            code="subject_mismatch",
        )
