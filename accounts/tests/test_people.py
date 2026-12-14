import pytest
from django.contrib.auth.hashers import identify_hasher
from django.urls import reverse

from accounts import services
from accounts.hashers import TEMPORARY_HASHER
from accounts.models import Student, User

pytestmark = pytest.mark.django_db


def test_create_student_with_temporary_password(program):
    student, password = services.create_student(
        matricule=" 23l0007 ", last_name="Abena", first_name="Joëlle", program=program, level=1
    )
    user = student.user
    assert user.identifier == "23L0007" and user.role == User.Role.STUDENT
    assert user.must_change_password is True
    assert len(password) == 12
    assert password not in user.password  # only a hash is stored
    assert identify_hasher(user.password).algorithm == TEMPORARY_HASHER
    assert user.check_password(password)


def test_student_create_view_shows_password_once(admin_client, program):
    data = {
        "matricule": "23L0008",
        "last_name": "Essomba",
        "first_name": "Luc",
        "program": program.pk,
        "level": 2,
    }
    response = admin_client.post(reverse("people:student_create"), data)
    assert response.status_code == 200
    assert "no-store" in response["Cache-Control"]
    password = response.context["password"]
    assert password in response.content.decode()
    assert Student.objects.get(user__identifier="23L0008").user.check_password(password)
    # Nothing in the list page reveals it again.
    assert password not in admin_client.get(reverse("people:student_list")).content.decode()


def test_login_is_case_insensitive_and_forces_password_change(client, program):
    student, password = services.create_student(
        matricule="23L0009", last_name="A", first_name="B", program=program, level=1
    )
    response = client.post(reverse("accounts:login"), {"username": "23l0009", "password": password})
    assert response.status_code == 302
    assert client.get(reverse("core:student_dashboard")).url == reverse("accounts:password_change")


def test_reset_password(admin_client, admin_user, student_profile):
    user = student_profile.user
    response = admin_client.post(reverse("people:reset_password", args=[user.pk]))
    password = response.context["password"]
    user.refresh_from_db()
    assert user.must_change_password and user.check_password(password)
    with pytest.raises(services.AccountError):
        services.reset_password(actor=admin_user, target=admin_user)


def test_student_search_and_filters(admin_client, student_profile, program):
    url = reverse("people:student_list")
    assert "22L0100" in admin_client.get(url, {"q": "ngon"}).content.decode()
    assert "22L0100" not in admin_client.get(url, {"q": "zzz"}).content.decode()
    assert "22L0100" in admin_client.get(url, {"program": program.pk, "level": 3}).content.decode()
    assert "22L0100" not in admin_client.get(url, {"level": 1}).content.decode()


def test_duplicate_matricule_rejected(admin_client, student_profile, program):
    data = {
        "matricule": "22l0100",
        "last_name": "X",
        "first_name": "Y",
        "program": program.pk,
        "level": 1,
    }
    html = admin_client.post(reverse("people:student_create"), data).content.decode()
    assert "Cet identifiant est déjà utilisé." in html


def test_create_admin_requires_valid_email(admin_client):
    html = admin_client.post(reverse("people:admin_create"), {"email": "nope"}).content.decode()
    assert "Saisissez une adresse email valide." in html
    response = admin_client.post(reverse("people:admin_create"), {"email": "Second@Example.test"})
    assert User.objects.get(identifier="second@example.test").role == User.Role.ADMIN
    assert "no-store" in response["Cache-Control"]


def test_last_active_admin_rule(admin_user):
    other = User.objects.create_user("b@example.test", "x", role=User.Role.ADMIN)
    with pytest.raises(services.AccountError) as exc:
        services.set_active(actor=admin_user, target=admin_user, active=False)
    assert exc.value.code == "deactivate_self"
    services.set_active(actor=admin_user, target=other, active=False)
    # `other` cannot now deactivate the only remaining active admin.
    with pytest.raises(services.AccountError) as exc:
        services.set_active(actor=other, target=admin_user, active=False)
    assert exc.value.code == "last_admin"
    assert User.objects.filter(role=User.Role.ADMIN, is_active=True).count() == 1


def test_set_active_view_messages(admin_client, admin_user):
    response = admin_client.post(
        reverse("people:set_active", args=[admin_user.pk]), {"active": "0"}, follow=True
    )
    assert "Vous ne pouvez pas désactiver votre propre compte." in response.content.decode()
    admin_user.refresh_from_db()
    assert admin_user.is_active


def test_people_pages_are_admin_only(client, student):
    client.force_login(student)
    for name in ("people:student_list", "people:admin_list", "people:student_create"):
        assert client.get(reverse(name)).status_code == 403
