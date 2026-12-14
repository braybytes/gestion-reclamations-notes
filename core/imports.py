"""Generic CSV import engine.

Flow: upload -> full validation without writing -> preview (valid rows + errors with
line, column and translated message) -> confirmation -> atomic all-or-nothing write.

Files: UTF-8 (BOM accepted), ``;`` or ``,`` separator (detected from the header),
decimal comma or point, at most 2 MB and 5000 data rows. Headers are technical and
stable whatever the interface language.
"""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass, field

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils.module_loading import import_string

from core.i18n import t

MAX_BYTES = 2 * 1024 * 1024
MAX_ROWS = 5000
FILE_COLUMN = ""  # issues about the whole file

IMPORTERS = {
    "subjects": "academics.importers.SubjectImporter",
    "students": "accounts.importers.StudentImporter",
    "grades": "grades.importers.GradeImporter",
}


def get_importer_class(kind: str):
    if kind not in IMPORTERS:
        raise KeyError(kind)
    return import_string(IMPORTERS[kind])


@dataclass
class Issue:
    line: int
    column: str
    message: str


@dataclass
class Report:
    columns: tuple[str, ...]
    valid_rows: list[tuple[int, dict]] = field(default_factory=list)
    issues: list[Issue] = field(default_factory=list)
    total_rows: int = 0

    @property
    def ok(self) -> bool:
        return not self.issues and bool(self.valid_rows)


class RowInvalid(Exception):  # noqa: N818 - control flow, not an error condition
    def __init__(self, issues: list[tuple[str, str]]):
        super().__init__(issues)
        self.issues = issues


class ImportAborted(Exception):  # noqa: N818
    def __init__(self, report: Report):
        super().__init__(report)
        self.report = report


def _file_issue(key: str, **params) -> Issue:
    return Issue(line=0, column=FILE_COLUMN, message=t(key, **params))


def read_csv(
    content: bytes, columns: tuple[str, ...]
) -> tuple[list[tuple[int, dict]], list[Issue]]:
    """Decode and split a CSV file. Returns (rows, file-level issues)."""
    if len(content) > MAX_BYTES:
        return [], [_file_issue("imports.errors.too_large", max_mb=MAX_BYTES // (1024 * 1024))]
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        return [], [_file_issue("imports.errors.encoding")]
    if not text.strip():
        return [], [_file_issue("imports.errors.empty")]

    header_line = text.lstrip().splitlines()[0]
    delimiter = ";" if ";" in header_line else ","
    reader = csv.reader(io.StringIO(text, newline=""), delimiter=delimiter)
    header = [h.strip().lower() for h in next(reader)]

    issues = []
    for column in columns:
        if column not in header:
            issues.append(Issue(1, column, t("imports.errors.missing_column", column=column)))
    for column in header:
        if column and column not in columns:
            issues.append(Issue(1, column, t("imports.errors.unknown_column", column=column)))
        elif header.count(column) > 1:
            issues.append(Issue(1, column, t("imports.errors.duplicate_column", column=column)))
    if issues:
        return [], _dedupe(issues)

    rows = []
    try:
        for values in reader:
            line = reader.line_num
            if not any(v.strip() for v in values):
                continue
            if len(rows) >= MAX_ROWS:
                return [], [_file_issue("imports.errors.too_many_rows", max_rows=MAX_ROWS)]
            if len(values) != len(header):
                issues.append(
                    Issue(
                        line,
                        FILE_COLUMN,
                        t("imports.errors.column_count", expected=len(header), found=len(values)),
                    )
                )
                continue
            rows.append((line, {h: v.strip() for h, v in zip(header, values, strict=True)}))
    except csv.Error:
        return [], [_file_issue("imports.errors.malformed")]
    if not rows and not issues:
        return [], [_file_issue("imports.errors.no_rows")]
    return rows, issues


def _dedupe(issues: list[Issue]) -> list[Issue]:
    seen, unique = set(), []
    for issue in issues:
        key = (issue.line, issue.column, issue.message)
        if key not in seen:
            seen.add(key)
            unique.append(issue)
    return unique


class BaseImporter:
    """Subclasses define ``kind``, ``columns``, ``example``, ``validate_row`` and ``apply``."""

    kind: str = ""
    columns: tuple[str, ...] = ()
    example: tuple[str, ...] = ()
    preview_columns: tuple[str, ...] = ()

    def __init__(self, options: dict | None = None, user=None):
        self.options = options or {}
        self.user = user

    # -- hooks ---------------------------------------------------------------
    def prepare(self) -> None:
        """Load reference data once (lookups by code, existing keys...)."""

    def validate_row(self, line: int, raw: dict) -> dict:
        raise NotImplementedError

    def apply(self, rows: list[dict]) -> dict:
        raise NotImplementedError

    def preview_values(self, cleaned: dict) -> list[str]:
        return [str(cleaned.get(c, "")) for c in self.preview_columns]

    # -- engine --------------------------------------------------------------
    @classmethod
    def template_csv(cls) -> str:
        """Downloadable template: UTF-8 with BOM, ``;`` separator, one example row."""
        return "﻿" + ";".join(cls.columns) + "\r\n" + ";".join(cls.example) + "\r\n"

    def validate(self, content: bytes) -> Report:
        report = Report(columns=self.columns)
        rows, issues = read_csv(content, self.columns)
        report.issues.extend(issues)
        report.total_rows = len(rows) + sum(1 for i in issues if i.line > 1)
        if not rows:
            return report
        self.prepare()
        for line, raw in rows:
            try:
                cleaned = self.validate_row(line, raw)
            except RowInvalid as exc:
                report.issues.extend(Issue(line, column, message) for column, message in exc.issues)
            else:
                report.valid_rows.append((line, cleaned))
        return report

    def run(self, content: bytes, filename: str) -> dict:
        """Validate again and write everything in one transaction, or nothing."""
        from core.models import ImportLog

        with transaction.atomic():
            report = self.validate(content)
            if not report.ok:
                raise ImportAborted(report)
            summary = self.apply([cleaned for _line, cleaned in report.valid_rows])
            ImportLog.objects.create(
                user=self.user,
                kind=self.kind,
                filename=filename[:255],
                row_count=len(report.valid_rows),
                details={k: v for k, v in summary.items() if isinstance(v, int)},
            )
        return summary


def collect(issues: list[tuple[str, str]], column: str, func, *args):
    """Run ``func``; on ValidationError record (column, message) and return None."""
    try:
        return func(*args)
    except ValidationError as exc:
        issues.append((column, exc.messages[0]))
        return None


def parse_int_in(raw: str, allowed, column: str, issues: list, key: str):
    try:
        value = int(raw)
    except (TypeError, ValueError):
        issues.append((column, t(key)))
        return None
    if value not in allowed:
        issues.append((column, t(key)))
        return None
    return value


def require_text(raw: str, column: str, issues: list, max_length: int):
    if not raw:
        issues.append((column, t("imports.errors.required", column=column)))
        return None
    if len(raw) > max_length:
        issues.append((column, t("imports.errors.too_long", column=column, max=max_length)))
        return None
    return raw
