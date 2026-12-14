"""Academic structure: years, terms (two per year), programs and subjects."""

from __future__ import annotations

import math
import re

from django.core.exceptions import ValidationError
from django.core.validators import RegexValidator
from django.db import models
from django.db.models import F, Q

from core.i18n import t, t_lazy

PROGRAM_CODE_PATTERN = r"^[A-Z]{2,5}$"
YEAR_LABEL_PATTERN = re.compile(r"^(\d{4})-(\d{4})$")
SUBJECT_CODE_PATTERN = re.compile(r"^\s*([A-Za-z]{2,5})\s*(\d)(\d)(\d)\s*$")

LEVELS = (1, 2, 3)
CURSUS_SEMESTERS = (1, 2, 3, 4, 5, 6)
SUBJECT_NUMBERS = (1, 2, 3, 4, 5, 6)


def level_for_semester(cursus_semester: int) -> int:
    """Level (1-3) of a cursus semester (1-6): S1-S2 -> 1, S3-S4 -> 2, S5-S6 -> 3."""
    return math.ceil(cursus_semester / 2)


class AcademicYear(models.Model):
    label = models.CharField(
        max_length=9,
        unique=True,
        error_messages={"unique": t_lazy("academics.year.errors.label_taken")},
    )
    start_date = models.DateField()
    end_date = models.DateField()
    is_current = models.BooleanField(default=False)

    class Meta:
        ordering = ["-start_date"]
        constraints = [
            models.UniqueConstraint(
                fields=["is_current"],
                condition=Q(is_current=True),
                name="academics_single_current_year",
                violation_error_message=t_lazy("academics.year.errors.current_taken"),
            ),
            models.CheckConstraint(
                condition=Q(end_date__gt=F("start_date")),
                name="academics_year_dates_ordered",
                violation_error_message=t_lazy("academics.year.errors.dates_order"),
            ),
        ]

    def __str__(self):
        return self.label

    def clean(self):
        match = YEAR_LABEL_PATTERN.match(self.label or "")
        if not match or int(match.group(2)) != int(match.group(1)) + 1:
            raise ValidationError({"label": t("academics.year.errors.label_format")})
        if self.start_date and self.end_date and self.end_date <= self.start_date:
            raise ValidationError({"end_date": t("academics.year.errors.dates_order")})

    @property
    def ordered_terms(self):
        return sorted(self.terms.all(), key=lambda term: term.rank)


class Term(models.Model):
    """One of the two semesters of an academic year (rank 1 or 2)."""

    class Rank(models.IntegerChoices):
        FIRST = 1, t_lazy("academics.term.rank_1")
        SECOND = 2, t_lazy("academics.term.rank_2")

    academic_year = models.ForeignKey(AcademicYear, on_delete=models.CASCADE, related_name="terms")
    rank = models.PositiveSmallIntegerField(choices=Rank.choices)
    start_date = models.DateField()
    end_date = models.DateField()
    claim_start = models.DateField()
    claim_end = models.DateField()

    class Meta:
        ordering = ["academic_year__start_date", "rank"]
        constraints = [
            models.UniqueConstraint(
                fields=["academic_year", "rank"],
                name="academics_unique_term_rank",
                violation_error_message=t_lazy("academics.term.errors.rank_taken"),
            ),
            models.CheckConstraint(
                condition=Q(rank__in=(1, 2)),
                name="academics_term_rank_1_or_2",
                violation_error_message=t_lazy("academics.term.errors.rank_invalid"),
            ),
            models.CheckConstraint(
                condition=Q(end_date__gt=F("start_date")),
                name="academics_term_dates_ordered",
                violation_error_message=t_lazy("academics.term.errors.dates_order"),
            ),
            models.CheckConstraint(
                condition=Q(claim_end__gte=F("claim_start")),
                name="academics_term_claim_ordered",
                violation_error_message=t_lazy("academics.term.errors.claim_order"),
            ),
            models.CheckConstraint(
                condition=Q(claim_start__gte=F("start_date")),
                name="academics_term_claim_after_start",
                violation_error_message=t_lazy("academics.term.errors.claim_before_start"),
            ),
        ]

    def __str__(self):
        return f"{self.academic_year} · {self.get_rank_display()}"

    def clean(self):
        errors = {}
        if self.start_date and self.end_date and self.end_date <= self.start_date:
            errors["end_date"] = t("academics.term.errors.dates_order")
        if self.claim_start and self.claim_end and self.claim_end < self.claim_start:
            errors["claim_end"] = t("academics.term.errors.claim_order")
        if self.claim_start and self.start_date and self.claim_start < self.start_date:
            errors["claim_start"] = t("academics.term.errors.claim_before_start")
        if errors:
            raise ValidationError(errors)


def validate_year_terms(year: AcademicYear, first: Term, second: Term) -> dict[str, list[str]]:
    """Cross-checks between a year and its two terms.

    Returns errors keyed by ``"year"``, ``"first"`` or ``"second"`` (empty when valid).
    Each term is assumed individually valid (see :meth:`Term.clean`).
    """
    errors: dict[str, list[str]] = {"year": [], "first": [], "second": []}
    if first.start_date < year.start_date:
        errors["first"].append(t("academics.term.errors.outside_year"))
    if second.end_date > year.end_date:
        errors["second"].append(t("academics.term.errors.outside_year"))
    if second.start_date <= first.end_date:
        errors["second"].append(t("academics.term.errors.second_before_first"))
    if second.claim_start <= first.claim_end:
        errors["second"].append(t("academics.term.errors.claim_overlap"))
    return {key: value for key, value in errors.items() if value}


class Program(models.Model):
    """A degree track (filière), e.g. INF."""

    code = models.CharField(
        max_length=5,
        unique=True,
        validators=[
            RegexValidator(PROGRAM_CODE_PATTERN, message=t_lazy("academics.program.errors.code"))
        ],
        error_messages={"unique": t_lazy("academics.program.errors.code_taken")},
    )
    name = models.CharField(max_length=150)

    class Meta:
        ordering = ["code"]
        constraints = [
            models.CheckConstraint(
                condition=Q(code__regex=PROGRAM_CODE_PATTERN),
                name="academics_program_code_format",
                violation_error_message=t_lazy("academics.program.errors.code"),
            ),
        ]

    def __str__(self):
        return f"{self.code} · {self.name}"


class Subject(models.Model):
    program = models.ForeignKey(Program, on_delete=models.PROTECT, related_name="subjects")
    level = models.PositiveSmallIntegerField(choices=[(n, n) for n in LEVELS])
    cursus_semester = models.PositiveSmallIntegerField(choices=[(n, n) for n in CURSUS_SEMESTERS])
    number = models.PositiveSmallIntegerField(choices=[(n, n) for n in SUBJECT_NUMBERS])
    title = models.CharField(max_length=200)

    class Meta:
        ordering = ["program__code", "cursus_semester", "number"]
        constraints = [
            models.UniqueConstraint(
                fields=["program", "cursus_semester", "number"],
                name="academics_unique_subject_slot",
                violation_error_message=t_lazy("academics.subject.errors.slot_taken"),
            ),
            models.CheckConstraint(
                condition=Q(level__gte=1, level__lte=3),
                name="academics_subject_level_range",
                violation_error_message=t_lazy("academics.subject.errors.level_mismatch"),
            ),
            models.CheckConstraint(
                condition=Q(cursus_semester__gte=1, cursus_semester__lte=6),
                name="academics_subject_semester_range",
                violation_error_message=t_lazy("academics.subject.errors.semester_range"),
            ),
            models.CheckConstraint(
                condition=Q(number__gte=1, number__lte=6),
                name="academics_subject_number_range",
                violation_error_message=t_lazy("academics.subject.errors.number_range"),
            ),
            # level == ceil(cursus_semester / 2)  <=>  2*level - 1 <= semester <= 2*level
            models.CheckConstraint(
                condition=Q(cursus_semester__lte=F("level") * 2)
                & Q(cursus_semester__gte=F("level") * 2 - 1),
                name="academics_subject_level_matches_semester",
                violation_error_message=t_lazy("academics.subject.errors.level_mismatch"),
            ),
        ]

    def __str__(self):
        return f"{self.code} · {self.title}"

    def clean(self):
        if self.cursus_semester and self.level != level_for_semester(self.cursus_semester):
            raise ValidationError(t("academics.subject.errors.level_mismatch"))

    @property
    def code(self) -> str:
        """Generated, never stored: ``"INF 345"`` = level 3, subject n°4, semester 5."""
        return f"{self.program.code} {self.level}{self.number}{self.cursus_semester}"

    @property
    def term_rank(self) -> int:
        """Odd cursus semesters are the first term of the year (S5 -> 1)."""
        return 1 if self.cursus_semester % 2 else 2

    @classmethod
    def parse_code(cls, raw_code: str) -> tuple[str, int, int, int]:
        """Split ``"INF 345"`` into ``("INF", level, number, semester)`` or raise."""
        code = (raw_code or "").strip()
        match = SUBJECT_CODE_PATTERN.match(code)
        if not match:
            raise ValidationError(
                t("academics.subject.errors.code_format", code=code), code="code_format"
            )
        program_code = match.group(1).upper()
        level, number, semester = (int(match.group(i)) for i in (2, 3, 4))
        if (
            level not in LEVELS
            or number not in SUBJECT_NUMBERS
            or semester not in CURSUS_SEMESTERS
            or level != level_for_semester(semester)
        ):
            raise ValidationError(
                t("academics.subject.errors.code_inconsistent", code=code),
                code="code_inconsistent",
            )
        return program_code, level, number, semester

    @classmethod
    def from_code(cls, raw_code: str, lookup: dict | None = None) -> Subject:
        """Return the subject for a code such as ``"INF 345"`` or raise ValidationError.

        ``lookup`` (see :meth:`build_lookup`) avoids one query per call in bulk imports.
        """
        program_code, _level, number, semester = cls.parse_code(raw_code)
        if lookup is not None:
            subject = lookup.get((program_code, semester, number))
        else:
            subject = (
                cls.objects.select_related("program")
                .filter(program__code=program_code, cursus_semester=semester, number=number)
                .first()
            )
        if subject is None:
            raise ValidationError(
                t("academics.subject.errors.code_unknown", code=(raw_code or "").strip()),
                code="code_unknown",
            )
        return subject

    @classmethod
    def build_lookup(cls) -> dict:
        return {
            (s.program.code, s.cursus_semester, s.number): s
            for s in cls.objects.select_related("program")
        }
