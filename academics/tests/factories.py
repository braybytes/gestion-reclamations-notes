import datetime as dt

from academics.models import AcademicYear, Program, Subject, Term, level_for_semester


def make_year(label="2026-2027", start=2026, current=False):
    year = AcademicYear.objects.create(
        label=label,
        start_date=dt.date(start, 10, 1),
        end_date=dt.date(start + 1, 7, 31),
        is_current=current,
    )
    Term.objects.create(
        academic_year=year,
        rank=1,
        start_date=dt.date(start, 10, 1),
        end_date=dt.date(start + 1, 2, 15),
        claim_start=dt.date(start + 1, 2, 1),
        claim_end=dt.date(start + 1, 2, 20),
    )
    Term.objects.create(
        academic_year=year,
        rank=2,
        start_date=dt.date(start + 1, 2, 16),
        end_date=dt.date(start + 1, 7, 15),
        claim_start=dt.date(start + 1, 7, 1),
        claim_end=dt.date(start + 1, 7, 25),
    )
    return year


def make_program(code="INF", name="Informatique"):
    return Program.objects.create(code=code, name=name)


def make_subject(program, cursus_semester=5, number=4, title="Compilation"):
    return Subject.objects.create(
        program=program,
        cursus_semester=cursus_semester,
        number=number,
        level=level_for_semester(cursus_semester),
        title=title,
    )
