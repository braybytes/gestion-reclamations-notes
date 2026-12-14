import importlib

import pytest
from django.test import override_settings
from django.urls import reverse

from accounts.models import User


@pytest.mark.django_db
def test_login_and_logout(client, admin_user, password):
    response = client.post(
        reverse("accounts:login"), {"username": admin_user.identifier, "password": password}
    )
    assert response.status_code == 302
    assert client.get(reverse("core:admin_dashboard")).status_code == 200
    response = client.post(reverse("accounts:logout"))
    assert response.status_code == 302
    assert client.get(reverse("core:admin_dashboard")).status_code == 302


@pytest.mark.django_db
def test_login_error_is_translated(client, student):
    client.cookies["lang"] = "en"
    html = client.post(
        reverse("accounts:login"), {"username": student.identifier, "password": "wrong"}
    ).content.decode()
    assert "Incorrect identifier or password." in html


@pytest.mark.django_db
def test_required_field_message_is_translated(client):
    html = client.post(reverse("accounts:login"), {"username": "", "password": ""}).content.decode()
    assert "Ce champ est obligatoire." in html


@pytest.mark.django_db
def test_session_cookie_attributes(client, student, password):
    response = client.post(
        reverse("accounts:login"), {"username": student.identifier, "password": password}
    )
    cookie = response.cookies["sessionid"]
    assert cookie["httponly"] is True
    assert cookie["samesite"] == "Lax"
    assert not cookie["secure"]  # dev


@pytest.mark.django_db
@override_settings(SESSION_COOKIE_SECURE=True)
def test_session_cookie_secure_when_enabled(client, student, password):
    response = client.post(
        reverse("accounts:login"), {"username": student.identifier, "password": password}
    )
    assert response.cookies["sessionid"]["secure"] is True


def test_prod_settings_enable_secure_cookies(monkeypatch):
    monkeypatch.setenv("SECRET_KEY", "x" * 50)
    monkeypatch.setenv("ALLOWED_HOSTS", "example.test")
    monkeypatch.setenv("DATABASE_URL", "postgres://u:p@localhost:5432/db")
    monkeypatch.delenv("SESSION_COOKIE_SECURE", raising=False)
    monkeypatch.setenv("DEBUG", "False")
    prod = importlib.import_module("config.settings.prod")
    prod = importlib.reload(prod)
    assert prod.DEBUG is False
    assert prod.ALLOWED_HOSTS == ["example.test"]
    assert prod.SECURE_HSTS_SECONDS >= 31_536_000 and prod.SECURE_SSL_REDIRECT is True
    assert prod.CSRF_COOKIE_SECURE is True
    assert prod.MIDDLEWARE[1] == "whitenoise.middleware.WhiteNoiseMiddleware"
    assert "Manifest" in prod.STORAGES["staticfiles"]["BACKEND"]
    assert prod.SESSION_COOKIE_SECURE is True
    assert prod.SESSION_COOKIE_HTTPONLY is True
    assert prod.SESSION_COOKIE_SAMESITE == "Lax"
    assert prod.I18N_STRICT is False


def test_csrf_is_enforced(db, student, password):
    from django.test import Client

    strict = Client(enforce_csrf_checks=True)
    response = strict.post(
        reverse("accounts:login"), {"username": student.identifier, "password": password}
    )
    assert response.status_code == 403


@pytest.mark.django_db
def test_forced_password_change(client, password):
    user = User.objects.create_user("22L0001", password, must_change_password=True)
    client.force_login(user)
    response = client.get(reverse("core:student_dashboard"))
    assert response.url == reverse("accounts:password_change")

    response = client.post(
        reverse("accounts:password_change"),
        {"current_password": password, "new_password1": "short", "new_password2": "short"},
    )
    assert "au moins 8 caractères" in response.content.decode()

    new = "Nouveau-mot-2026"
    response = client.post(
        reverse("accounts:password_change"),
        {"current_password": password, "new_password1": new, "new_password2": new},
    )
    assert response.status_code == 302
    user.refresh_from_db()
    assert user.must_change_password is False and user.check_password(new)
    assert client.get(reverse("core:student_dashboard")).status_code == 200
