import pytest
from django.urls import reverse

from academics.models import AcademicYear, Program, Subject

from .factories import make_program, make_subject, make_year

pytestmark = pytest.mark.django_db

YEAR_POST = {
    "label": "2026-2027",
    "start_date": "2026-10-01",
    "end_date": "2027-07-31",
    "s1-start_date": "2026-10-01",
    "s1-end_date": "2027-02-15",
    "s1-claim_start": "2027-02-01",
    "s1-claim_end": "2027-02-20",
    "s2-start_date": "2027-02-16",
    "s2-end_date": "2027-07-15",
    "s2-claim_start": "2027-07-01",
    "s2-claim_end": "2027-07-25",
}


def test_student_cannot_access(client, student):
    client.force_login(student)
    assert client.get(reverse("academics:year_list")).status_code == 403


def test_create_year_with_two_terms(admin_client):
    response = admin_client.post(reverse("academics:year_create"), YEAR_POST)
    assert response.status_code == 302
    year = AcademicYear.objects.get(label="2026-2027")
    assert sorted(term.rank for term in year.terms.all()) == [1, 2]


def test_year_form_rejects_overlapping_terms(admin_client):
    data = {**YEAR_POST, "s2-start_date": "2027-02-10"}
    response = admin_client.post(reverse("academics:year_create"), data)
    assert response.status_code == 200
    assert "Le semestre 2 doit commencer après la fin du semestre 1." in response.content.decode()
    assert not AcademicYear.objects.exists()


def test_update_year_terms(admin_client):
    year = make_year()
    data = {**YEAR_POST, "s1-claim_end": "2027-02-25"}
    admin_client.post(reverse("academics:year_update", args=[year.pk]), data)
    assert year.terms.get(rank=1).claim_end.day == 25
    assert year.terms.count() == 2


def test_set_current_action(admin_client):
    old = make_year("2025-2026", 2025, current=True)
    new = make_year("2026-2027", 2026)
    admin_client.post(reverse("academics:year_set_current", args=[new.pk]))
    assert AcademicYear.objects.get(is_current=True) == new
    old.refresh_from_db()
    assert not old.is_current
    html = admin_client.get(reverse("academics:year_list")).content.decode()
    assert "Année courante" in html


def test_program_delete_is_protected(admin_client):
    program = make_program()
    make_subject(program)
    response = admin_client.post(
        reverse("academics:program_delete", args=[program.pk]), follow=True
    )
    assert Program.objects.filter(pk=program.pk).exists()
    assert "Suppression impossible" in response.content.decode()


def test_program_code_uppercased(admin_client):
    admin_client.post(reverse("academics:program_create"), {"code": "mat", "name": "Maths"})
    assert Program.objects.filter(code="MAT").exists()


def test_create_subject_derives_level(admin_client):
    program = make_program()
    data = {"program": program.pk, "cursus_semester": 5, "number": 4, "title": "Compilation"}
    response = admin_client.post(reverse("academics:subject_create"), data)
    assert response.status_code == 302
    subject = Subject.objects.get()
    assert (subject.level, subject.code) == (3, "INF 345")


def test_subject_duplicate_slot_message(admin_client):
    program = make_program()
    make_subject(program, 5, 4)
    data = {"program": program.pk, "cursus_semester": 5, "number": 4, "title": "Autre"}
    html = admin_client.post(reverse("academics:subject_create"), data).content.decode()
    assert "porte déjà ce numéro" in html


def test_subject_list_filters_and_htmx_partial(admin_client):
    inf, mat = make_program("INF"), make_program("MAT", "Maths")
    make_subject(inf, 5, 4)
    make_subject(inf, 1, 1, "Algo")
    make_subject(mat, 3, 2, "Analyse")
    url = reverse("academics:subject_list")
    html = admin_client.get(url, {"program": inf.pk, "level": 3}).content.decode()
    assert "INF 345" in html and "INF 111" not in html and "MAT 223" not in html
    partial = admin_client.get(url, {"cursus_semester": 3}, HTTP_HX_REQUEST="true")
    body = partial.content.decode()
    assert "MAT 223" in body and "<html" not in body
