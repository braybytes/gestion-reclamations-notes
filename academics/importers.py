"""CSV import of subjects."""

from core.i18n import t
from core.imports import BaseImporter, RowInvalid, parse_int_in, require_text

from .models import CURSUS_SEMESTERS, SUBJECT_NUMBERS, Program, Subject, level_for_semester


class SubjectImporter(BaseImporter):
    kind = "subjects"
    columns = ("program_code", "cursus_semester", "number", "title")
    example = ("INF", "5", "4", "Compilation")
    preview_columns = ("code", "title")

    def prepare(self):
        self.programs = {p.code: p for p in Program.objects.all()}
        self.existing = set(Subject.objects.values_list("program_id", "cursus_semester", "number"))
        self.seen: dict[tuple, int] = {}

    def validate_row(self, line, raw):
        issues = []
        program = self.programs.get(raw["program_code"].upper())
        if program is None:
            issues.append(
                ("program_code", t("imports.errors.unknown_program", code=raw["program_code"]))
            )
        semester = parse_int_in(
            raw["cursus_semester"],
            CURSUS_SEMESTERS,
            "cursus_semester",
            issues,
            "imports.errors.semester",
        )
        number = parse_int_in(
            raw["number"], SUBJECT_NUMBERS, "number", issues, "imports.errors.number"
        )
        title = require_text(raw["title"], "title", issues, 200)
        if program and semester and number:
            key = (program.pk, semester, number)
            if key in self.seen:
                issues.append(
                    ("number", t("imports.errors.duplicate_in_file", line=self.seen[key]))
                )
            elif key in self.existing:
                issues.append(("number", t("academics.subject.errors.slot_taken")))
            else:
                self.seen[key] = line
        if issues:
            raise RowInvalid(issues)
        subject = Subject(
            program=program,
            cursus_semester=semester,
            number=number,
            level=level_for_semester(semester),
            title=title,
        )
        return {"subject": subject, "code": subject.code, "title": title}

    def apply(self, rows):
        created = Subject.objects.bulk_create([row["subject"] for row in rows])
        return {"created": len(created)}
