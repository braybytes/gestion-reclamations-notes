"""CSV import of students. Initial passwords are returned to the caller, never stored."""

import re

from django.contrib.auth.hashers import make_password

from academics.models import Program
from core.i18n import t
from core.imports import BaseImporter, RowInvalid, parse_int_in, require_text

from .hashers import TEMPORARY_HASHER
from .models import MATRICULE_PATTERN, Student, User
from .passwords import generate_password


class StudentImporter(BaseImporter):
    kind = "students"
    columns = ("matricule", "last_name", "first_name", "program_code", "level")
    example = ("21L0042", "MBARGA", "Aline", "INF", "1")
    preview_columns = ("matricule", "last_name", "first_name", "program_code", "level")

    def prepare(self):
        self.programs = {p.code: p for p in Program.objects.all()}
        self.existing = {i.upper() for i in User.objects.values_list("identifier", flat=True)}
        self.seen: dict[str, int] = {}

    def validate_row(self, line, raw):
        issues = []
        matricule = raw["matricule"].upper()
        if not re.match(MATRICULE_PATTERN, matricule):
            issues.append(("matricule", t("people.errors.matricule_format")))
        elif matricule in self.seen:
            issues.append(
                ("matricule", t("imports.errors.duplicate_in_file", line=self.seen[matricule]))
            )
        elif matricule in self.existing:
            issues.append(("matricule", t("people.errors.identifier_taken")))
        else:
            self.seen[matricule] = line
        last_name = require_text(raw["last_name"], "last_name", issues, 100)
        first_name = require_text(raw["first_name"], "first_name", issues, 100)
        program = self.programs.get(raw["program_code"].upper())
        if program is None:
            issues.append(
                ("program_code", t("imports.errors.unknown_program", code=raw["program_code"]))
            )
        level = parse_int_in(raw["level"], (1, 2, 3), "level", issues, "imports.errors.level")
        if issues:
            raise RowInvalid(issues)
        return {
            "matricule": matricule,
            "last_name": last_name,
            "first_name": first_name,
            "program": program,
            "program_code": program.code,
            "level": level,
        }

    def apply(self, rows):
        credentials, users = [], []
        for row in rows:
            password = generate_password()
            users.append(
                User(
                    identifier=row["matricule"],
                    role=User.Role.STUDENT,
                    must_change_password=True,
                    password=make_password(password, hasher=TEMPORARY_HASHER),
                )
            )
            credentials.append((row["matricule"], row["last_name"], row["first_name"], password))
        User.objects.bulk_create(users)
        by_identifier = {
            u.identifier: u
            for u in User.objects.filter(identifier__in=[r["matricule"] for r in rows])
        }
        Student.objects.bulk_create(
            [
                Student(
                    user=by_identifier[row["matricule"]],
                    last_name=row["last_name"],
                    first_name=row["first_name"],
                    program=row["program"],
                    level=row["level"],
                )
                for row in rows
            ]
        )
        return {"created": len(rows), "credentials": credentials}
