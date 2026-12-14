import datetime as dt
from decimal import Decimal

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection

from academics.models import Term
from academics.services import CLAIM_TIMEZONE
from academics.tests.factories import make_subject, make_year
from accounts.models import Student, User
from claims import services
from claims.models import Attachment, Claim, StatusHistory
from claims.signals import claim_status_changed, claim_submitted
from grades.models import Grade

from .conftest import REASON

pytestmark = pytest.mark.django_db


def submit(student_profile, grade, **kwargs):
    return services.submit_claim(
        user=student_profile.user, grade_id=grade.pk, reason=REASON, **kwargs
    )


# --- Claim window ----------------------------------------------------------------


def _at(date, hour, minute=0):
    return dt.datetime.combine(date, dt.time(hour, minute), tzinfo=CLAIM_TIMEZONE)


def test_claim_window_bounds_are_inclusive_local_dates(student_profile, grade, year):
    term = Term.objects.get(academic_year=year, rank=1)
    start, end = term.claim_start, term.claim_end
    for moment, allowed in [
        (_at(start - dt.timedelta(days=1), 23, 59), False),
        (_at(start, 0, 0), True),
        (_at(end, 23, 59), True),
        (_at(end + dt.timedelta(days=1), 0, 0), False),
    ]:
        if allowed:
            services.submit_claim(
                user=student_profile.user, grade_id=grade.pk, reason=REASON, now=moment
            )
            # Next case on a fresh grade (one claim per grade).
            grade = Grade.objects.create(
                student=student_profile,
                subject=make_subject(
                    student_profile.program, 5, (grade.subject.number % 6) + 1, "X"
                ),
                academic_year=year,
                value=Decimal("10"),
            )
        else:
            with pytest.raises(services.ClaimError) as exc:
                services.submit_claim(
                    user=student_profile.user, grade_id=grade.pk, reason=REASON, now=moment
                )
            assert exc.value.code == "window_closed"


def test_submission_creates_claim_history_and_signal(open_term, student_profile, grade):
    received = []
    handler = lambda **kw: received.append(kw)  # noqa: E731
    claim_submitted.connect(handler)
    try:
        claim = submit(student_profile, grade)
    finally:
        claim_submitted.disconnect(handler)
    assert claim.status == Claim.Status.SUBMITTED and claim.term == open_term
    entry = claim.history.get()
    assert (entry.from_status, entry.to_status, entry.actor) == (
        "",
        "submitted",
        student_profile.user,
    )
    assert received[0]["claim"] == claim


def test_one_claim_per_grade(open_term, student_profile, grade):
    submit(student_profile, grade)
    with pytest.raises(services.ClaimError) as exc:
        submit(student_profile, grade)
    assert exc.value.code == "already_claimed"
    assert Claim.objects.count() == 1


def test_wrong_semester(open_term, student_profile, grade_s2):
    with pytest.raises(services.ClaimError) as exc:
        submit(student_profile, grade_s2)
    assert exc.value.code == "wrong_term"


def test_wrong_year(open_term, student_profile, program):
    old_year = make_year("2025-2026", 2025)
    old_grade = Grade.objects.create(
        student=student_profile,
        subject=make_subject(program, 5, 2, "Ancienne"),
        academic_year=old_year,
        value=Decimal("9"),
    )
    with pytest.raises(services.ClaimError) as exc:
        submit(student_profile, old_grade)
    assert exc.value.code == "wrong_year"


def test_reason_length(open_term, student_profile, grade):
    for reason in ("trop court", "x" * 2001):
        with pytest.raises(services.ClaimError) as exc:
            services.submit_claim(user=student_profile.user, grade_id=grade.pk, reason=reason)
        assert exc.value.code == "reason_length"


def test_cannot_claim_someone_elses_grade(open_term, grade, program, password):
    other_user = User.objects.create_user("22L0200", password, role=User.Role.STUDENT)
    Student.objects.create(
        user=other_user, last_name="Autre", first_name="A", program=program, level=3
    )
    with pytest.raises(services.ClaimError) as exc:
        services.submit_claim(user=other_user, grade_id=grade.pk, reason=REASON)
    assert exc.value.code == "not_found"
    assert not Claim.objects.exists()


# --- Transitions -----------------------------------------------------------------


@pytest.fixture
def claim(open_term, student_profile, grade):
    return submit(student_profile, grade)


def test_full_cycle_accept_updates_grade_and_keeps_old_value(claim, admin_user, grade):
    changes = []
    handler = lambda **kw: changes.append((kw["from_status"], kw["to_status"]))  # noqa: E731
    claim_status_changed.connect(handler)
    try:
        services.take_in_review(actor=admin_user, claim_id=claim.pk)
        services.decide(
            actor=admin_user,
            claim_id=claim.pk,
            accept=True,
            response="Erreur de report confirmée.",
            new_value="12,5",
        )
    finally:
        claim_status_changed.disconnect(handler)
    claim.refresh_from_db()
    grade.refresh_from_db()
    assert claim.status == Claim.Status.ACCEPTED
    assert (claim.old_value, claim.new_value) == (Decimal("8.5"), Decimal("12.5"))
    assert grade.value == Decimal("12.5")
    assert claim.decided_by == admin_user and claim.decided_at
    assert changes == [("submitted", "in_review"), ("in_review", "accepted")]
    assert list(claim.history.values_list("to_status", flat=True)) == [
        "submitted",
        "in_review",
        "accepted",
    ]
    assert grade.history.first().history_user == admin_user


def test_reject_keeps_grade(claim, admin_user, grade):
    services.take_in_review(actor=admin_user, claim_id=claim.pk)
    services.decide(
        actor=admin_user, claim_id=claim.pk, accept=False, response="La copie a été vérifiée."
    )
    grade.refresh_from_db()
    claim.refresh_from_db()
    assert claim.status == Claim.Status.REJECTED and grade.value == Decimal("8.5")
    assert claim.old_value is None and claim.admin_response == "La copie a été vérifiée."


@pytest.mark.parametrize(
    ("kwargs", "code"),
    [
        ({"accept": True, "response": "court", "new_value": "12"}, "response_length"),
        (
            {"accept": True, "response": "Réponse suffisante.", "new_value": ""},
            "new_value_required",
        ),
        ({"accept": True, "response": "Réponse suffisante.", "new_value": "8,50"}, "same_value"),
    ],
)
def test_decision_validation(claim, admin_user, grade, kwargs, code):
    services.take_in_review(actor=admin_user, claim_id=claim.pk)
    with pytest.raises(services.ClaimError) as exc:
        services.decide(actor=admin_user, claim_id=claim.pk, **kwargs)
    assert exc.value.code == code
    grade.refresh_from_db()
    assert grade.value == Decimal("8.5")


def test_new_value_out_of_range(claim, admin_user):
    services.take_in_review(actor=admin_user, claim_id=claim.pk)
    with pytest.raises(services.ValidationError):
        services.decide(
            actor=admin_user,
            claim_id=claim.pk,
            accept=True,
            response="Réponse suffisante.",
            new_value="21",
        )


def test_invalid_transitions(claim, admin_user, student_profile):
    # Decide before taking in charge.
    with pytest.raises(services.ClaimError) as exc:
        services.decide(
            actor=admin_user, claim_id=claim.pk, accept=False, response="Réponse suffisante."
        )
    assert exc.value.code == "invalid_transition"
    services.take_in_review(actor=admin_user, claim_id=claim.pk)
    # Take twice.
    with pytest.raises(services.ClaimError):
        services.take_in_review(actor=admin_user, claim_id=claim.pk)
    services.decide(
        actor=admin_user, claim_id=claim.pk, accept=False, response="Réponse suffisante."
    )
    # Decide again after the final state.
    with pytest.raises(services.ClaimError):
        services.decide(
            actor=admin_user,
            claim_id=claim.pk,
            accept=True,
            response="Réponse suffisante.",
            new_value="15",
        )
    # A student cannot act as an admin.
    with pytest.raises(services.ClaimError) as exc:
        services.take_in_review(actor=student_profile.user, claim_id=claim.pk)
    assert exc.value.code == "forbidden"
    assert claim.history.count() == 3


def test_two_decisions_on_the_same_claim(claim, admin_user, grade, password):
    """The second decision re-reads the locked row and finds it already decided."""
    other_admin = User.objects.create_user("b@example.test", password, role=User.Role.ADMIN)
    services.take_in_review(actor=admin_user, claim_id=claim.pk)
    services.decide(
        actor=admin_user,
        claim_id=claim.pk,
        accept=True,
        response="Erreur confirmée.",
        new_value="14",
    )
    with pytest.raises(services.ClaimError) as exc:
        services.decide(
            actor=other_admin,
            claim_id=claim.pk,
            accept=True,
            response="Autre décision.",
            new_value="16",
        )
    assert exc.value.code == "invalid_transition"
    grade.refresh_from_db()
    assert grade.value == Decimal("14")
    assert claim.history.filter(to_status__in=["accepted", "rejected"]).count() == 1


@pytest.mark.django_db(transaction=True)
@pytest.mark.skipif(connection.vendor != "postgresql", reason="row locks need PostgreSQL")
def test_concurrent_decisions_postgresql(
    open_term, student_profile, grade, admin_user
):  # pragma: no cover
    import threading

    from django.db import connections

    claim = submit(student_profile, grade)
    services.take_in_review(actor=admin_user, claim_id=claim.pk)
    barrier, results = threading.Barrier(2), []

    def worker(value):
        try:
            barrier.wait()
            services.decide(
                actor=admin_user,
                claim_id=claim.pk,
                accept=True,
                response="Décision concurrente.",
                new_value=value,
            )
            results.append("ok")
        except services.ClaimError as exc:
            results.append(exc.code)
        finally:
            connections.close_all()

    threads = [threading.Thread(target=worker, args=(v,)) for v in ("14", "16")]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert sorted(results) == ["invalid_transition", "ok"]
    assert StatusHistory.objects.filter(claim=claim, to_status="accepted").count() == 1


# --- History immutability --------------------------------------------------------


def test_history_is_immutable(claim):
    entry = claim.history.get()
    entry.comment = "falsifié"
    with pytest.raises(services.ValidationError):
        entry.save()
    with pytest.raises(services.ValidationError):
        entry.delete()
    with pytest.raises(services.ValidationError):
        StatusHistory.objects.filter(pk=entry.pk).update(comment="x")
    with pytest.raises(services.ValidationError):
        StatusHistory.objects.all().delete()
    entry.refresh_from_db()
    assert entry.comment == ""


# --- Attachments -----------------------------------------------------------------

PDF = b"%PDF-1.4\n%test\n"
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 16
JPG = b"\xff\xd8\xff\xe0" + b"\x00" * 16


def test_valid_attachments_get_random_names(open_term, student_profile, grade, settings):
    files = [
        SimpleUploadedFile("relevé.pdf", PDF),
        SimpleUploadedFile("copie.PNG", PNG),
        SimpleUploadedFile("c.jpeg", JPG),
    ]
    claim = submit(student_profile, grade, files=files)
    names = list(claim.attachments.values_list("original_name", "content_type"))
    assert names == [
        ("relevé.pdf", "application/pdf"),
        ("copie.PNG", "image/png"),
        ("c.jpeg", "image/jpeg"),
    ]
    for attachment in claim.attachments.all():
        assert "relev" not in attachment.file.name and "copie" not in attachment.file.name
        assert attachment.file.path.startswith(str(settings.PRIVATE_MEDIA_ROOT))


@pytest.mark.parametrize(
    ("upload", "code_fragment"),
    [
        (SimpleUploadedFile("script.exe", b"MZ\x90"), "seuls les fichiers"),
        (SimpleUploadedFile("faux.pdf", b"<html>not a pdf</html>"), "le contenu ne correspond pas"),
        (SimpleUploadedFile("image.png", JPG), "le contenu ne correspond pas"),
        (SimpleUploadedFile("gros.pdf", PDF + b"0" * (5 * 1024 * 1024)), "dépasse 5 Mo"),
    ],
)
def test_invalid_attachments(open_term, student_profile, grade, upload, code_fragment):
    with pytest.raises(services.ValidationError) as exc:
        submit(student_profile, grade, files=[upload])
    assert code_fragment in " ".join(exc.value.messages)
    assert not Claim.objects.exists() and not Attachment.objects.exists()


def test_too_many_attachments(open_term, student_profile, grade):
    files = [SimpleUploadedFile(f"f{i}.pdf", PDF) for i in range(6)]
    with pytest.raises(services.ValidationError):
        submit(student_profile, grade, files=files)
    assert not Claim.objects.exists()


def test_files_removed_when_transaction_fails(open_term, student_profile, grade, settings):
    def boom(**kwargs):
        raise RuntimeError("receiver failure")

    claim_submitted.connect(boom)
    try:
        with pytest.raises(RuntimeError):
            submit(student_profile, grade, files=[SimpleUploadedFile("a.pdf", PDF)])
    finally:
        claim_submitted.disconnect(boom)
    assert not Claim.objects.exists()
    stored = (
        list((settings.PRIVATE_MEDIA_ROOT / "claims").glob("*"))
        if (settings.PRIVATE_MEDIA_ROOT / "claims").exists()
        else []
    )
    assert stored == []
