import datetime as dt

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from academics.models import AcademicYear, Program, Subject, Term, validate_year_terms

from .factories import make_program, make_subject, make_year

pytestmark = pytest.mark.django_db


def test_subject_code_is_generated():
    subject = make_subject(make_program("INF"), cursus_semester=5, number=4)
    assert subject.code == "INF 345"
    assert "code" not in [f.name for f in Subject._meta.fields]


@pytest.mark.parametrize(
    ("semester", "level", "rank"),
    [(1, 1, 1), (2, 1, 2), (3, 2, 1), (4, 2, 2), (5, 3, 1), (6, 3, 2)],
)
def test_level_and_term_rank_follow_semester(semester, level, rank):
    subject = make_subject(make_program(), cursus_semester=semester, number=1)
    assert subject.level == level
    assert subject.term_rank == rank


def test_level_semester_mismatch_rejected_by_clean():
    subject = Subject(program=make_program(), level=2, cursus_semester=5, number=1, title="X")
    with pytest.raises(ValidationError):
        subject.full_clean()


def test_level_semester_mismatch_rejected_by_database():
    program = make_program()
    with pytest.raises(IntegrityError), transaction.atomic():
        Subject.objects.create(program=program, level=2, cursus_semester=5, number=1, title="X")


def test_subject_slot_is_unique():
    program = make_program()
    make_subject(program, cursus_semester=5, number=4)
    with pytest.raises(ValidationError):
        Subject(program=program, level=3, cursus_semester=5, number=4, title="Y").full_clean()


def test_program_code_format():
    for bad in ("I", "INFORM", "inf", "IN1"):
        with pytest.raises(ValidationError):
            Program(code=bad, name="X").full_clean()
    Program(code="INF", name="X").full_clean()
    with pytest.raises(IntegrityError), transaction.atomic():
        Program.objects.create(code="inf", name="X")


def test_only_one_current_year_in_database():
    make_year("2025-2026", 2025, current=True)
    with pytest.raises(IntegrityError), transaction.atomic():
        AcademicYear.objects.create(
            label="2026-2027",
            start_date=dt.date(2026, 10, 1),
            end_date=dt.date(2027, 7, 31),
            is_current=True,
        )


def test_year_label_format():
    year = AcademicYear(
        label="2026-2028", start_date=dt.date(2026, 10, 1), end_date=dt.date(2027, 7, 1)
    )
    with pytest.raises(ValidationError):
        year.full_clean()


def test_term_claim_rules():
    year = make_year()
    term = Term(
        academic_year=year,
        rank=1,
        start_date=dt.date(2026, 10, 1),
        end_date=dt.date(2027, 2, 15),
        claim_start=dt.date(2026, 9, 30),
        claim_end=dt.date(2027, 2, 20),
    )
    with pytest.raises(ValidationError) as exc:
        term.clean()
    assert "claim_start" in exc.value.message_dict
    term.claim_start, term.claim_end = dt.date(2027, 2, 10), dt.date(2027, 2, 5)
    with pytest.raises(ValidationError) as exc:
        term.clean()
    assert "claim_end" in exc.value.message_dict
    # The claim window may end after the semester.
    term.claim_start, term.claim_end = dt.date(2027, 2, 10), dt.date(2027, 3, 10)
    term.clean()


def test_second_term_must_start_after_first():
    year = make_year()
    first, second = year.ordered_terms
    second.start_date = first.end_date
    assert "second" in validate_year_terms(year, first, second)


def test_from_code_returns_subject():
    subject = make_subject(make_program("INF"), cursus_semester=5, number=4)
    assert Subject.from_code("INF 345") == subject
    assert Subject.from_code("  inf 345 ") == subject


@pytest.mark.parametrize("code", ["", "INF", "INF34", "INF 3456", "I 345", "INF-345", "INF 3A5"])
def test_from_code_invalid_format(code):
    with pytest.raises(ValidationError) as exc:
        Subject.from_code(code)
    assert exc.value.code == "code_format"


@pytest.mark.parametrize("code", ["INF 245", "INF 375", "INF 307", "INF 405", "INF 140"])
def test_from_code_inconsistent(code):
    with pytest.raises(ValidationError) as exc:
        Subject.from_code(code)
    assert exc.value.code == "code_inconsistent"


def test_from_code_unknown_subject_message_is_translated():
    make_program("INF")
    with pytest.raises(ValidationError) as exc:
        Subject.from_code("INF 112")
    assert exc.value.code == "code_unknown"
    assert "INF 112" in exc.value.messages[0]
