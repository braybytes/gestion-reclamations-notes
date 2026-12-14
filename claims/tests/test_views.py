from decimal import Decimal

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from accounts.models import Student, User
from claims import services
from claims.models import Claim

from .conftest import REASON

pytestmark = pytest.mark.django_db
PDF = b"%PDF-1.4\n%test\n"


@pytest.fixture
def student_client(client, student_profile):
    client.force_login(student_profile.user)
    return client


@pytest.fixture
def intruder(program, password):
    user = User.objects.create_user("22L0999", password, role=User.Role.STUDENT)
    Student.objects.create(user=user, last_name="Intrus", first_name="I", program=program, level=3)
    return user


@pytest.fixture
def claim(open_term, student_profile, grade):
    return services.submit_claim(
        user=student_profile.user,
        grade_id=grade.pk,
        reason=REASON,
        files=[SimpleUploadedFile("copie.pdf", PDF)],
    )


def test_my_grades_shows_claim_button_only_when_eligible(
    student_client, open_term, grade, grade_s2
):
    html = student_client.get(reverse("claims:student_grades")).content.decode()
    assert reverse("claims:create", args=[grade.pk]) in html
    assert reverse("claims:create", args=[grade_s2.pk]) not in html
    assert "Période fermée" in html


def test_my_grades_without_open_window(student_client, year, grade):
    html = student_client.get(reverse("claims:student_grades")).content.decode()
    assert "Réclamer" not in html and "Période fermée" in html


def test_submit_through_form(student_client, open_term, grade):
    url = reverse("claims:create", args=[grade.pk])
    response = student_client.post(
        url, {"reason": REASON, "attachments": [SimpleUploadedFile("a.pdf", PDF)]}
    )
    claim = Claim.objects.get()
    assert response.url == reverse("claims:student_detail", args=[claim.pk])
    assert claim.attachments.count() == 1
    html = student_client.get(reverse("claims:student_grades")).content.decode()
    assert "Réclamation déposée" in html
    # Second attempt is refused.
    assert student_client.get(url).status_code == 302


def test_form_reports_bad_file(student_client, open_term, grade):
    response = student_client.post(
        reverse("claims:create", args=[grade.pk]),
        {"reason": REASON, "attachments": [SimpleUploadedFile("x.pdf", b"nope")]},
    )
    assert response.status_code == 200
    assert "le contenu ne correspond pas" in response.content.decode()
    assert not Claim.objects.exists()


def test_idor_student_cannot_reach_other_students_objects(client, intruder, claim, grade):
    client.force_login(intruder)
    assert client.get(reverse("claims:create", args=[grade.pk])).status_code == 404
    assert (
        client.post(reverse("claims:create", args=[grade.pk]), {"reason": REASON}).status_code
        == 404
    )
    assert client.get(reverse("claims:student_detail", args=[claim.pk])).status_code == 404
    attachment = claim.attachments.get()
    assert client.get(reverse("claims:attachment", args=[attachment.pk])).status_code == 404
    assert claim.pk not in [
        c.pk for c in client.get(reverse("claims:student_list")).context["claims"]
    ]


def test_student_cannot_use_admin_screens(student_client, claim):
    assert student_client.get(reverse("claims:admin_list")).status_code == 403
    assert student_client.get(reverse("claims:admin_detail", args=[claim.pk])).status_code == 403
    assert (
        student_client.post(reverse("claims:admin_action", args=[claim.pk, "take"])).status_code
        == 403
    )
    claim.refresh_from_db()
    assert claim.status == Claim.Status.SUBMITTED


def test_admin_cannot_use_student_screens(admin_client, grade):
    assert admin_client.get(reverse("claims:student_grades")).status_code == 403


def test_attachment_download_for_owner_and_admin(student_client, admin_user, claim, client):
    attachment = claim.attachments.get()
    url = reverse("claims:attachment", args=[attachment.pk])
    response = student_client.get(url)
    assert response.status_code == 200 and b"".join(response.streaming_content) == PDF
    assert "copie.pdf" in response["Content-Disposition"]
    assert response["X-Content-Type-Options"] == "nosniff"
    client.force_login(admin_user)
    assert client.get(url).status_code == 200


def test_attachment_requires_login(client, claim):
    url = reverse("claims:attachment", args=[claim.attachments.get().pk])
    assert client.get(url).status_code == 302


def test_student_detail_timeline(student_client, claim, admin_user):
    services.take_in_review(actor=admin_user, claim_id=claim.pk)
    html = student_client.get(reverse("claims:student_detail", args=[claim.pk])).content.decode()
    assert "Réclamation déposée" in html and "Déposée → En cours d&#x27;examen" in html
    assert admin_user.identifier not in html  # admin identity not shown to students


def test_admin_queue_counters_and_filters(admin_client, claim):
    response = admin_client.get(reverse("claims:admin_list"))
    assert ("Déposée", 1) in [(str(label), n) for label, n in response.context["counters"]]
    assert (
        len(
            admin_client.get(reverse("claims:admin_list"), {"status": "accepted"}).context["claims"]
        )
        == 0
    )
    assert len(admin_client.get(reverse("claims:admin_list"), {"q": "0100"}).context["claims"]) == 1
    assert (
        len(
            admin_client.get(reverse("claims:admin_list"), {"cursus_semester": 6}).context["claims"]
        )
        == 0
    )


def test_admin_htmx_actions(admin_client, claim, grade):
    take = reverse("claims:admin_action", args=[claim.pk, "take"])
    response = admin_client.post(take, HTTP_HX_REQUEST="true")
    assert response.status_code == 200 and 'id="claim-body"' in response.content.decode()
    accept = reverse("claims:admin_action", args=[claim.pk, "accept"])
    response = admin_client.post(
        accept,
        {"accept-new_value": "8,5", "accept-response": "Erreur confirmée."},
        HTTP_HX_REQUEST="true",
    )
    assert "doit être différente" in response.content.decode()
    response = admin_client.post(
        accept,
        {"accept-new_value": "13", "accept-response": "Erreur confirmée."},
        HTTP_HX_REQUEST="true",
    )
    assert "Réclamation acceptée" in response.content.decode()
    grade.refresh_from_db()
    assert grade.value == Decimal("13")


def test_admin_reject_without_htmx(admin_client, claim):
    admin_client.post(reverse("claims:admin_action", args=[claim.pk, "take"]))
    response = admin_client.post(
        reverse("claims:admin_action", args=[claim.pk, "reject"]), {"reject-response": "court"}
    )
    assert response.status_code == 200
    response = admin_client.post(
        reverse("claims:admin_action", args=[claim.pk, "reject"]),
        {"reject-response": "Copie vérifiée, note correcte."},
    )
    assert response.status_code == 302
    claim.refresh_from_db()
    assert claim.status == Claim.Status.REJECTED
    assert (
        admin_client.post(reverse("claims:admin_action", args=[claim.pk, "nope"])).status_code
        == 404
    )
