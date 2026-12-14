from decimal import Decimal

import pytest
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from academics.models import Subject
from academics.tests.factories import make_subject
from accounts.importers import StudentImporter
from accounts.models import Student, User
from core import imports
from core.imports import ImportAborted, read_csv
from core.models import ImportLog
from grades.importers import GradeImporter
from grades.models import Grade

pytestmark = pytest.mark.django_db
SUBJECT_COLS = ("program_code", "cursus_semester", "number", "title")


def csv_bytes(text, bom=True):
    return (("\ufeff" if bom else "") + text).encode("utf-8")


def messages(report):
    return [(i.line, i.column, i.message) for i in report.issues]


# --- File-level errors ---------------------------------------------------------


def test_template_has_bom_semicolon_and_example():
    from academics.importers import SubjectImporter

    text = SubjectImporter.template_csv()
    assert text.startswith("\ufeff")
    header, example = text.strip("\ufeff\r\n").split("\r\n")
    assert header == "program_code;cursus_semester;number;title"
    assert example.count(";") == 3


def test_too_large(monkeypatch):
    monkeypatch.setattr(imports, "MAX_BYTES", 10)
    _rows, issues = read_csv(b"x" * 11, SUBJECT_COLS)
    assert "Mo" in issues[0].message


def test_bad_encoding():
    _rows, issues = read_csv("program_code;title\nINF;Équipe".encode("latin-1"), SUBJECT_COLS)
    assert issues[0].message == "Le fichier doit être encodé en UTF-8."


def test_empty_file():
    assert read_csv(b"", SUBJECT_COLS)[1][0].message == "Le fichier est vide."


def test_header_only():
    _rows, issues = read_csv(
        csv_bytes("program_code;cursus_semester;number;title\r\n"), SUBJECT_COLS
    )
    assert issues[0].message == "Le fichier ne contient aucune ligne de données."


def test_missing_and_unknown_columns():
    _rows, issues = read_csv(
        csv_bytes("program_code;semestre;number;title\nINF;1;1;A"), SUBJECT_COLS
    )
    found = {(i.line, i.column) for i in issues}
    assert (1, "cursus_semester") in found and (1, "semestre") in found


def test_too_many_rows(monkeypatch):
    monkeypatch.setattr(imports, "MAX_ROWS", 2)
    body = "program_code;cursus_semester;number;title\n" + "INF;1;1;A\n" * 3
    _rows, issues = read_csv(csv_bytes(body), SUBJECT_COLS)
    assert "2 lignes" in issues[0].message


def test_column_count_and_delimiter_detection():
    rows, issues = read_csv(
        csv_bytes('program_code,cursus_semester,number,title\nINF,1,1,"A, B"\nINF,1\n'),
        SUBJECT_COLS,
    )
    assert rows[0][1]["title"] == "A, B"
    assert issues[0].line == 3 and "2 au lieu de 4" in issues[0].message


# --- Subjects ------------------------------------------------------------------


def test_subject_import_errors_and_success(program, admin_user):
    from academics.importers import SubjectImporter

    make_subject(program, 5, 4)
    body = (
        "program_code;cursus_semester;number;title\n"
        "XXX;1;1;Algo\n"  # unknown program
        "INF;7;1;Algo\n"  # bad semester
        "INF;1;9;Algo\n"  # bad number
        "INF;1;1;\n"  # missing title
        "INF;5;4;Doublon\n"  # exists in DB
        "inf;2;1;Bases\n"  # ok (case-insensitive code)
        "INF;2;1;Encore\n"  # duplicate in file
    )
    report = SubjectImporter(user=admin_user).validate(csv_bytes(body))
    found = {(line, column) for line, column, _ in messages(report)}
    assert found == {
        (2, "program_code"),
        (3, "cursus_semester"),
        (4, "number"),
        (5, "title"),
        (6, "number"),
        (8, "number"),
    }
    assert not report.ok

    ok = SubjectImporter(user=admin_user).run(
        csv_bytes("program_code;cursus_semester;number;title\nINF;2;1;Bases\n"), "s.csv"
    )
    assert ok == {"created": 1}
    assert Subject.objects.get(cursus_semester=2).code == "INF 112"
    assert ImportLog.objects.get().row_count == 1


# --- Students ------------------------------------------------------------------


def test_student_import_errors(program, student_profile, admin_user):
    body = (
        "matricule;last_name;first_name;program_code;level\n"
        "22L0100;A;B;INF;1\n"  # exists
        "bad id!;A;B;INF;1\n"  # format
        "24L0001;;B;INF;1\n"  # last name required
        "24L0002;A;B;GC;1\n"  # unknown program
        "24L0003;A;B;INF;4\n"  # level
        "24L0004;A;B;INF;1\n"
        "24l0004;C;D;INF;2\n"  # duplicate in file
    )
    report = StudentImporter(user=admin_user).validate(csv_bytes(body))
    found = {(line, column) for line, column, _ in messages(report)}
    assert found == {
        (2, "matricule"),
        (3, "matricule"),
        (4, "last_name"),
        (5, "program_code"),
        (6, "level"),
        (8, "matricule"),
    }


def test_student_import_flow_and_one_time_credentials(admin_client, program):
    body = (
        "matricule;last_name;first_name;program_code;level\n"
        "24L0001;Abena;Joëlle;INF;1\n"
        "24L0002;Bilong;Marc;INF;2\n"
    )
    upload = SimpleUploadedFile("students.csv", csv_bytes(body), content_type="text/csv")
    response = admin_client.post(reverse("imports:upload", args=["students"]), {"file": upload})
    token = response.context["token"]
    assert token and not Student.objects.exists()  # preview only

    response = admin_client.post(reverse("imports:confirm", args=["students"]), {"token": token})
    assert Student.objects.count() == 2
    assert User.objects.get(identifier="24L0001").must_change_password
    cred_url = reverse("imports:credentials", args=[response.context["token"]])

    download = admin_client.get(cred_url)
    text = download.content.decode("utf-8-sig")
    line = [row for row in text.splitlines() if row.startswith("24L0001")][0]
    password = line.split(";")[-1]
    assert User.objects.get(identifier="24L0001").check_password(password)
    assert "no-store" in download["Cache-Control"]
    # Second download refused.
    assert admin_client.get(cred_url).status_code == 302
    # Replaying the confirmation does nothing.
    admin_client.post(reverse("imports:confirm", args=["students"]), {"token": token})
    assert Student.objects.count() == 2


def test_credentials_bound_to_session(client, admin_user, program):
    cache.set(
        "imports:credentials:tok",
        {"user_id": admin_user.pk, "session_key": "other", "rows": []},
        60,
    )
    client.force_login(admin_user)
    assert client.get(reverse("imports:credentials", args=["tok"])).status_code == 302
    assert cache.get("imports:credentials:tok") is not None


# --- Grades --------------------------------------------------------------------


@pytest.fixture
def grade_setup(program, year, student_profile):
    return {
        "s345": make_subject(program, 5, 4),
        "s361": make_subject(program, 6, 1, "Réseaux"),
        "s111": make_subject(program, 1, 1, "Algo"),
    }


def test_grade_import_errors(grade_setup, year, student_profile, admin_user):
    Grade.objects.create(
        student=student_profile, subject=grade_setup["s361"], academic_year=year, value=Decimal("9")
    )
    body = (
        "matricule;subject_code;value\n"
        "99X9999;INF 345;10\n"  # unknown student
        "22L0100;INF345X;10\n"  # code format
        "22L0100;INF 115;10\n"  # inconsistent code
        "22L0100;INF 999;10\n"  # inconsistent (digits)
        "22L0100;INF 336;10\n"  # unknown subject (level 3, n3, S6)
        "22L0100;INF 111;10\n"  # level mismatch
        "22L0100;INF 345;21\n"  # range
        "22L0100;INF 345;abc\n"  # invalid
        "22L0100;INF 316;12\n"  # existing grade
    )
    options = {"academic_year": year}
    report = GradeImporter(options, user=admin_user).validate(csv_bytes(body))
    by_line = {line: (column, message) for line, column, message in messages(report)}
    assert by_line[2][0] == "matricule"
    assert by_line[3] == (
        "subject_code",
        "Code matière invalide « INF345X » : format attendu « INF 345 ».",
    )
    assert "incohérent" in by_line[4][1] and "incohérent" in by_line[5][1]
    assert "Aucune matière" in by_line[6][1]
    assert "ne correspond pas" in by_line[7][1]
    assert by_line[8] == ("value", "La note doit être comprise entre 0 et 20.")
    line9 = {(column, message) for line, column, message in messages(report) if line == 9}
    assert ("value", "Saisissez un nombre, par exemple 12,5.") in line9
    assert any(column == "subject_code" and "ligne 8" in message for column, message in line9)
    assert "9,00" in by_line[10][1]


def test_grade_import_duplicate_in_file_and_update(grade_setup, year, student_profile, admin_user):
    body = "matricule;subject_code;value\n22L0100;INF 345;10\n22L0100;inf 345;11\n"
    report = GradeImporter({"academic_year": year}, user=admin_user).validate(csv_bytes(body))
    assert messages(report)[0][:2] == (3, "subject_code")

    Grade.objects.create(
        student=student_profile, subject=grade_setup["s361"], academic_year=year, value=Decimal("9")
    )
    body = "matricule;subject_code;value\n22L0100;INF 316;12,75\n22L0100;INF 345;14.5\n"
    summary = GradeImporter({"academic_year": year, "update_existing": True}, user=admin_user).run(
        csv_bytes(body), "g.csv"
    )
    assert summary == {"created": 1, "updated": 1}
    updated = Grade.objects.get(subject=grade_setup["s361"])
    assert updated.value == Decimal("12.75")
    assert updated.history.count() == 2


def test_import_is_atomic(grade_setup, year, admin_user, monkeypatch):
    body = "matricule;subject_code;value\n22L0100;INF 345;10\n22L0100;INF 316;11\n"

    def boom(objs, model, **kwargs):
        Grade.objects.create(
            **{f: getattr(objs[0], f) for f in ("student", "subject", "academic_year", "value")}
        )
        raise RuntimeError("disk full")

    monkeypatch.setattr("grades.importers.bulk_create_with_history", boom)
    with pytest.raises(RuntimeError):
        GradeImporter({"academic_year": year}, user=admin_user).run(csv_bytes(body), "g.csv")
    assert not Grade.objects.exists()
    assert not ImportLog.objects.exists()


def test_run_revalidates(grade_setup, year, admin_user):
    body = csv_bytes("matricule;subject_code;value\n22L0100;INF 345;10\n")
    Grade.objects.create(
        student=Student.objects.get(),
        subject=grade_setup["s345"],
        academic_year=year,
        value=Decimal("5"),
    )
    with pytest.raises(ImportAborted):
        GradeImporter({"academic_year": year}, user=admin_user).run(body, "g.csv")


def test_grade_import_through_views(admin_client, grade_setup, year):
    upload = SimpleUploadedFile(
        "g.csv", csv_bytes("matricule;subject_code;value\n22L0100;INF 345;15,5\n")
    )
    response = admin_client.post(
        reverse("imports:upload", args=["grades"]), {"file": upload, "academic_year": year.pk}
    )
    token = response.context["token"]
    admin_client.post(reverse("imports:confirm", args=["grades"]), {"token": token})
    assert Grade.objects.get().value == Decimal("15.5")
    index = admin_client.get(reverse("imports:index")).content.decode()
    assert "g.csv" in index


def test_upload_with_errors_has_no_confirmation(admin_client, program):
    upload = SimpleUploadedFile(
        "s.csv", csv_bytes("program_code;cursus_semester;number;title\nXX;1;1;A\n")
    )
    response = admin_client.post(reverse("imports:upload", args=["subjects"]), {"file": upload})
    assert response.context["token"] is None
    assert "Filière inconnue" in response.content.decode()


def test_template_download_and_unknown_kind(admin_client):
    response = admin_client.get(reverse("imports:template", args=["grades"]))
    assert response.content.decode("utf-8").startswith("\ufeffmatricule;subject_code;value")
    assert admin_client.get("/administration/imports/nope/").status_code == 404
