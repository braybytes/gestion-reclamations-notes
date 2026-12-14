"""CSV import of grades for one academic year (chosen in the form)."""

from django.core.exceptions import ValidationError
from simple_history.utils import bulk_create_with_history, bulk_update_with_history

from academics.models import Subject
from accounts.models import Student
from core.i18n import format_number, t
from core.imports import BaseImporter, RowInvalid

from .fields import parse_grade
from .models import Grade, check_subject_matches_student


class GradeImporter(BaseImporter):
    kind = "grades"
    columns = ("matricule", "subject_code", "value")
    example = ("21L0042", "INF 345", "12,5")
    preview_columns = ("matricule", "subject_code", "value_display", "action")

    def prepare(self):
        self.year = self.options["academic_year"]
        self.update_existing = bool(self.options.get("update_existing"))
        self.students = {
            s.user.identifier.upper(): s for s in Student.objects.select_related("user", "program")
        }
        self.subjects = Subject.build_lookup()
        self.existing = {
            (g.student_id, g.subject_id): g for g in Grade.objects.filter(academic_year=self.year)
        }
        self.seen: dict[tuple, int] = {}

    def validate_row(self, line, raw):
        issues = []
        student = self.students.get(raw["matricule"].upper())
        if student is None:
            issues.append(
                ("matricule", t("grades.errors.unknown_student", matricule=raw["matricule"]))
            )
        subject = None
        try:
            subject = Subject.from_code(raw["subject_code"], lookup=self.subjects)
        except ValidationError as exc:
            issues.append(("subject_code", exc.messages[0]))
        value = None
        try:
            value = parse_grade(raw["value"])
        except ValidationError as exc:
            issues.append(("value", exc.messages[0]))
        existing = None
        if student and subject:
            key = (student.pk, subject.pk)
            existing = self.existing.get(key)
            if existing is None:
                try:
                    check_subject_matches_student(subject, student)
                except ValidationError as exc:
                    issues.append(("subject_code", exc.messages[0]))
            if key in self.seen:
                issues.append(
                    ("subject_code", t("imports.errors.duplicate_in_file", line=self.seen[key]))
                )
            else:
                self.seen[key] = line
            if existing is not None and not self.update_existing:
                issues.append(
                    ("value", t("imports.errors.grade_exists", value=format_number(existing.value)))
                )
        if issues:
            raise RowInvalid(issues)
        return {
            "student": student,
            "subject": subject,
            "value": value,
            "existing": existing,
            "matricule": student.matricule,
            "subject_code": subject.code,
            "value_display": format_number(value),
            "action": t("imports.actions.update") if existing else t("imports.actions.create"),
        }

    def apply(self, rows):
        to_create, to_update = [], []
        for row in rows:
            if row["existing"] is not None:
                grade = row["existing"]
                grade.value = row["value"]
                to_update.append(grade)
            else:
                to_create.append(
                    Grade(
                        student=row["student"],
                        subject=row["subject"],
                        academic_year=self.year,
                        value=row["value"],
                    )
                )
        if to_create:
            bulk_create_with_history(to_create, Grade, default_user=self.user)
        if to_update:
            bulk_update_with_history(to_update, Grade, ["value"], default_user=self.user)
        return {"created": len(to_create), "updated": len(to_update)}
