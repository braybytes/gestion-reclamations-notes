import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from academics.models import AcademicYear, Program, Subject
from academics.services import get_open_claim_term
from accounts.models import Student, User
from claims.models import Claim
from notifications.models import Notification

pytestmark = pytest.mark.django_db


def test_seed_demo(settings, capsys):
    settings.DEBUG = True
    settings.DEV_SEED_PASSWORD = "demo-pass-2026"
    call_command("seed_demo")
    out = capsys.readouterr().out
    assert AcademicYear.objects.get(is_current=True)
    assert get_open_claim_term() is not None
    assert set(Program.objects.values_list("code", flat=True)) == {"INF", "GC"}
    for code in ("INF", "GC"):
        assert set(
            Subject.objects.filter(program__code=code).values_list("cursus_semester", flat=True)
        ) == set(range(1, 7))
    assert User.objects.filter(role=User.Role.ADMIN).count() == 1
    assert Student.objects.count() == 20
    assert set(Claim.objects.values_list("status", flat=True)) == {
        "submitted",
        "in_review",
        "accepted",
        "rejected",
    }
    assert Notification.objects.exists()
    assert "admin@example.test" in out and "demo-pass-2026" in out
    with pytest.raises(CommandError):
        call_command("seed_demo")
    call_command("seed_demo", reset=True)
    assert Student.objects.count() == 20


def test_seed_demo_refused_outside_debug(settings):
    settings.DEBUG = False
    with pytest.raises(CommandError):
        call_command("seed_demo")
