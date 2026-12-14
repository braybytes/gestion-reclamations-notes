import datetime as dt

import pytest
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from claims import services
from claims.signals import claim_status_changed
from claims.tests.conftest import REASON, grade, open_term  # noqa: F401 - fixtures
from core.i18n import format_relative
from notifications.models import Notification

pytestmark = pytest.mark.django_db


@pytest.fixture
def admins(admin_user, password):
    second = User.objects.create_user("b@example.test", password, role=User.Role.ADMIN)
    User.objects.create_user("off@example.test", password, role=User.Role.ADMIN, is_active=False)
    return [admin_user, second]


@pytest.fixture
def claim(open_term, student_profile, grade, admins):  # noqa: F811
    return services.submit_claim(user=student_profile.user, grade_id=grade.pk, reason=REASON)


def test_submission_notifies_each_active_admin_once(claim, admins, student_profile):
    notes = Notification.objects.filter(type="claim_submitted")
    assert sorted(n.recipient_id for n in notes) == sorted(a.pk for a in admins)
    assert not Notification.objects.filter(recipient=student_profile.user).exists()
    assert notes[0].params == {"subject_code": "INF 345", "matricule": "22L0100"}


def test_each_transition_notifies_the_student_once(claim, admin_user, student_profile):
    student = student_profile.user
    services.take_in_review(actor=admin_user, claim_id=claim.pk)
    assert list(Notification.objects.filter(recipient=student).values_list("type", flat=True)) == [
        "claim_in_review"
    ]
    services.decide(
        actor=admin_user,
        claim_id=claim.pk,
        accept=True,
        response="Erreur confirmée.",
        new_value="12,5",
    )
    accepted = Notification.objects.get(recipient=student, type="claim_accepted")
    assert accepted.params["new_value"] == "12.50" and accepted.params["old_value"] == "8.50"
    assert Notification.objects.filter(recipient=student).count() == 2
    # Admins received nothing for these transitions.
    assert Notification.objects.filter(recipient=admin_user).count() == 1


def test_rejection_notifies_student(claim, admin_user, student_profile):
    services.take_in_review(actor=admin_user, claim_id=claim.pk)
    services.decide(actor=admin_user, claim_id=claim.pk, accept=False, response="Copie vérifiée.")
    assert (
        Notification.objects.filter(recipient=student_profile.user, type="claim_rejected").count()
        == 1
    )


def test_rendering_follows_reader_language(claim, admin_user, student_profile):
    services.take_in_review(actor=admin_user, claim_id=claim.pk)
    services.decide(
        actor=admin_user,
        claim_id=claim.pk,
        accept=True,
        response="Erreur confirmée.",
        new_value="12.5",
    )
    note = Notification.objects.get(type="claim_accepted")
    assert (
        note.render("fr")
        == "Votre réclamation sur INF 345 est acceptée : nouvelle note 12,50 (ancienne 8,50)."
    )
    assert (
        note.render("en")
        == "Your claim on INF 345 was accepted: new grade 12.50 (previously 8.50)."
    )
    assert "params" not in note.render("en")


def test_list_page_in_english(client, claim, admin_user):
    admin_user.language = "en"  # the reader's own preference
    admin_user.save()
    client.force_login(admin_user)
    html = client.get(reverse("notifications:list")).content.decode()
    assert "New claim from 22L0100 on INF 345." in html and "just now" in html


def test_no_notification_when_transaction_fails(claim, admin_user, student_profile):
    def boom(**kwargs):
        raise RuntimeError("after the notification receiver")

    claim_status_changed.connect(boom)
    try:
        with pytest.raises(RuntimeError):
            services.take_in_review(actor=admin_user, claim_id=claim.pk)
    finally:
        claim_status_changed.disconnect(boom)
    assert not Notification.objects.filter(recipient=student_profile.user).exists()
    claim.refresh_from_db()
    assert claim.status == "submitted"


def test_failed_submission_creates_no_notification(open_term, student_profile, grade, admins):  # noqa: F811
    with pytest.raises(services.ClaimError):
        services.submit_claim(user=student_profile.user, grade_id=grade.pk, reason="court")
    assert not Notification.objects.exists()


def test_isolation_between_users(client, claim, admins):
    first, second = admins
    note = Notification.objects.get(recipient=first)
    client.force_login(second)
    assert client.get(reverse("notifications:open", args=[note.pk])).status_code == 404
    note.refresh_from_db()
    assert note.read_at is None
    ids = [n.pk for n in client.get(reverse("notifications:list")).context["notifications"]]
    assert note.pk not in ids and len(ids) == 1
    client.post(reverse("notifications:read_all"))
    note.refresh_from_db()
    assert note.read_at is None  # other user's read-all did not touch it


def test_exact_counter_and_open_marks_read(client, claim, admin_user, student_profile):
    services.take_in_review(actor=admin_user, claim_id=claim.pk)
    services.decide(actor=admin_user, claim_id=claim.pk, accept=False, response="Copie vérifiée.")
    client.force_login(student_profile.user)
    count_url = reverse("notifications:count")
    assert '<span class="code">(2)</span>' in client.get(count_url).content.decode()
    assert client.get(reverse("claims:student_list")).context["unread_notifications"] == 2

    note = Notification.objects.filter(recipient=student_profile.user).first()
    response = client.get(reverse("notifications:open", args=[note.pk]))
    assert response.url == reverse("claims:student_detail", args=[claim.pk])
    assert '<span class="code">(1)</span>' in client.get(count_url).content.decode()

    client.post(reverse("notifications:read_all"))
    html = client.get(count_url).content.decode()
    assert "Notifications" in html and 'class="code"' not in html and "non lue" not in html


def test_unread_first_and_pagination(client, admin_user):
    now = timezone.now()
    for i in range(25):
        Notification.objects.create(
            recipient=admin_user,
            type="claim_submitted",
            params={"subject_code": "INF 345", "matricule": f"M{i}"},
            created_at=now - dt.timedelta(minutes=i),
            read_at=now if i < 3 else None,
        )
    client.force_login(admin_user)
    page = client.get(reverse("notifications:list")).context["notifications"]
    assert len(page) == 20
    assert all(n.read_at is None for n in page)
    assert [n.params["matricule"] for n in page[:2]] == ["M3", "M4"]
    page2 = client.get(reverse("notifications:list"), {"page": 2}).context["notifications"]
    assert [n.params["matricule"] for n in page2][-3:] == ["M0", "M1", "M2"]


def test_count_endpoint_stops_polling_when_logged_out(client):
    assert client.get(reverse("notifications:count")).status_code == 286


def test_count_endpoint_allowed_during_forced_password_change(client, student):
    student.must_change_password = True
    student.save()
    client.force_login(student)
    assert client.get(reverse("notifications:count")).status_code == 200


def test_header_has_polite_polling_region(client, admin_user):
    client.force_login(admin_user)
    html = client.get(reverse("core:admin_dashboard")).content.decode()
    assert 'aria-live="polite"' in html and 'hx-trigger="every 60s"' in html


@override_settings(TIME_ZONE="Africa/Douala")
def test_relative_dates():
    now = timezone.now()
    assert format_relative(now - dt.timedelta(seconds=5), "fr", now) == "à l'instant"
    assert format_relative(now - dt.timedelta(minutes=1), "en", now) == "1 minute ago"
    assert format_relative(now - dt.timedelta(hours=3), "fr", now) == "il y a 3 heures"
    assert format_relative(now - dt.timedelta(days=2), "en", now) == "2 days ago"
    assert "2026" in format_relative(
        dt.datetime(2026, 1, 5, tzinfo=dt.UTC), "fr", dt.datetime(2026, 3, 1, tzinfo=dt.UTC)
    )
