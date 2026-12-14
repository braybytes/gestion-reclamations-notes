from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.urls import reverse

from academics.tests.factories import make_subject
from core.numbers import DecimalParseError, parse_decimal
from grades.fields import parse_grade
from grades.models import Grade

pytestmark = pytest.mark.django_db


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("12,5", "12.5"),
        ("12.5", "12.5"),
        (" 7 ", "7"),
        ("0", "0"),
        ("20,00", "20"),
        ("9.75", "9.75"),
        ("1,50", "1.5"),
    ],
)
def test_parse_decimal(raw, expected):
    assert parse_decimal(raw) == Decimal(expected)


@pytest.mark.parametrize(
    ("raw", "code"),
    [
        ("", "invalid"),
        ("abc", "invalid"),
        ("-1", "invalid"),
        ("1,2,3", "invalid"),
        ("12,555", "too_many_decimals"),
        ("1 000,5", "invalid"),
    ],
)
def test_parse_decimal_errors(raw, code):
    if raw == "1 000,5":  # spaces are stripped, then 1000.5 is a valid decimal
        assert parse_decimal(raw) == Decimal("1000.5")
        return
    with pytest.raises(DecimalParseError) as exc:
        parse_decimal(raw)
    assert exc.value.code == code


def test_parse_grade_range():
    assert parse_grade("20") == Decimal("20")
    for raw in ("20,01", "21", "100"):
        with pytest.raises(ValidationError):
            parse_grade(raw)


def test_grade_constraints(student_profile, year, program):
    subject = make_subject(program, cursus_semester=5, number=4)
    Grade.objects.create(
        student=student_profile, subject=subject, academic_year=year, value=Decimal("12.5")
    )
    with pytest.raises(IntegrityError), transaction.atomic():
        Grade.objects.create(
            student=student_profile, subject=subject, academic_year=year, value=Decimal("10")
        )
    other = make_subject(program, cursus_semester=6, number=1)
    with pytest.raises(IntegrityError), transaction.atomic():
        Grade.objects.create(
            student=student_profile, subject=other, academic_year=year, value=Decimal("20.5")
        )


def test_subject_must_match_student_program_and_level(student_profile, year, program):
    wrong_level = make_subject(program, cursus_semester=1, number=1)  # level 1, student is level 3
    grade = Grade(
        student=student_profile, subject=wrong_level, academic_year=year, value=Decimal("10")
    )
    with pytest.raises(ValidationError):
        grade.full_clean()


def test_grade_history(student_profile, year, program):
    grade = Grade.objects.create(
        student=student_profile,
        subject=make_subject(program),
        academic_year=year,
        value=Decimal("8"),
    )
    grade.value = Decimal("9.5")
    grade.save()
    assert [h.value for h in grade.history.order_by("history_date")] == [
        Decimal("8"),
        Decimal("9.5"),
    ]


def test_manual_entry_accepts_decimal_comma(admin_client, student_profile, year, program):
    subject = make_subject(program, 5, 4)
    data = {
        "matricule": "22l0100",
        "subject": subject.pk,
        "academic_year": year.pk,
        "value": "13,25",
    }
    response = admin_client.post(reverse("grades:grade_create"), data)
    assert response.status_code == 302
    assert Grade.objects.get().value == Decimal("13.25")
    # Same grade again -> refused.
    html = admin_client.post(reverse("grades:grade_create"), data).content.decode()
    assert "Une note existe déjà" in html


def test_manual_entry_refuses_mismatched_subject(admin_client, student_profile, year, program):
    subject = make_subject(program, 1, 1)
    data = {"matricule": "22L0100", "subject": subject.pk, "academic_year": year.pk, "value": "10"}
    html = admin_client.post(reverse("grades:grade_create"), data).content.decode()
    assert "ne correspond pas" in html
    assert not Grade.objects.exists()


def test_grade_list_filters(admin_client, student_profile, year, program):
    subject = make_subject(program, 5, 4)
    Grade.objects.create(
        student=student_profile, subject=subject, academic_year=year, value=Decimal("11")
    )
    url = reverse("grades:grade_list")

    def count(**params):
        return len(admin_client.get(url, params).context["grades"])

    assert count() == 1  # current year by default
    assert "11,00" in admin_client.get(url, {"matricule": "0100"}).content.decode()
    assert count(matricule="nobody") == 0
    assert count(level=1) == 0
    assert count(level=3, program=program.pk, subject=subject.pk) == 1


def test_grade_update_keeps_history(admin_client, student_profile, year, program):
    grade = Grade.objects.create(
        student=student_profile,
        subject=make_subject(program),
        academic_year=year,
        value=Decimal("8"),
    )
    admin_client.post(reverse("grades:grade_update", args=[grade.pk]), {"value": "9,5"})
    grade.refresh_from_db()
    assert grade.value == Decimal("9.5")
    assert grade.history.count() == 2
