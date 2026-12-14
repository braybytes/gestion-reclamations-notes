import datetime as dt
from decimal import Decimal

import pytest

from academics.models import Term
from academics.services import _local_today
from academics.tests.factories import make_subject
from grades.models import Grade


@pytest.fixture
def open_term(year):
    """Semester 1 of the current year, with its claim window open today (Douala date)."""
    today = _local_today()
    Term.objects.filter(academic_year=year, rank=1).update(
        claim_start=today - dt.timedelta(days=1), claim_end=today + dt.timedelta(days=1)
    )
    return Term.objects.get(academic_year=year, rank=1)


@pytest.fixture
def grade(student_profile, year, program):
    """INF 345: level 3, cursus semester 5 -> term rank 1."""
    return Grade.objects.create(
        student=student_profile,
        subject=make_subject(program, 5, 4),
        academic_year=year,
        value=Decimal("8.5"),
    )


@pytest.fixture
def grade_s2(student_profile, year, program):
    """INF 316: cursus semester 6 -> term rank 2."""
    return Grade.objects.create(
        student=student_profile,
        subject=make_subject(program, 6, 1, "Réseaux"),
        academic_year=year,
        value=Decimal("11"),
    )


REASON = "La note de l'examen final ne correspond pas à ma copie corrigée."
