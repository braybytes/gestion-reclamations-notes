import importlib

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from accounts.models import User

pytestmark = pytest.mark.django_db


def test_creates_admin_once_and_never_overwrites(monkeypatch):
    monkeypatch.setenv("ADMIN_EMAIL", "Admin@Example.org")
    monkeypatch.setenv("ADMIN_PASSWORD", "first-Password-2026")
    call_command("ensure_admin")
    admin = User.objects.get(identifier="admin@example.org")
    assert admin.role == User.Role.ADMIN and admin.is_superuser and not admin.must_change_password
    assert admin.check_password("first-Password-2026")

    monkeypatch.setenv("ADMIN_PASSWORD", "changed-Password-2026")
    call_command("ensure_admin")
    admin.refresh_from_db()
    assert admin.check_password("first-Password-2026")
    assert User.objects.count() == 1


def test_does_nothing_without_variables(monkeypatch):
    monkeypatch.delenv("ADMIN_EMAIL", raising=False)
    monkeypatch.delenv("ADMIN_PASSWORD", raising=False)
    call_command("ensure_admin")
    assert not User.objects.exists()


def test_rejects_invalid_email(monkeypatch):
    monkeypatch.setenv("ADMIN_EMAIL", "not-an-email")
    monkeypatch.setenv("ADMIN_PASSWORD", "x")
    with pytest.raises(CommandError):
        call_command("ensure_admin")


def test_render_hostname_is_trusted(monkeypatch):
    monkeypatch.setenv("SECRET_KEY", "x" * 50)
    monkeypatch.setenv("DATABASE_URL", "postgres://u:p@localhost:5432/db")
    monkeypatch.setenv("ALLOWED_HOSTS", "")
    monkeypatch.setenv("RENDER_EXTERNAL_HOSTNAME", "reclamations.onrender.com")
    prod = importlib.reload(importlib.import_module("config.settings.prod"))
    assert "reclamations.onrender.com" in prod.ALLOWED_HOSTS
    assert "https://reclamations.onrender.com" in prod.CSRF_TRUSTED_ORIGINS


def test_railway_domain_and_healthcheck_are_trusted(monkeypatch):
    monkeypatch.setenv("SECRET_KEY", "x" * 50)
    monkeypatch.setenv("DATABASE_URL", "postgres://u:p@localhost:5432/db")
    monkeypatch.setenv("ALLOWED_HOSTS", "")
    monkeypatch.delenv("RENDER_EXTERNAL_HOSTNAME", raising=False)
    monkeypatch.setenv("RAILWAY_PUBLIC_DOMAIN", "reclamations.up.railway.app")
    monkeypatch.setenv("RAILWAY_ENVIRONMENT_NAME", "production")
    prod = importlib.reload(importlib.import_module("config.settings.prod"))
    assert "reclamations.up.railway.app" in prod.ALLOWED_HOSTS
    assert "healthcheck.railway.app" in prod.ALLOWED_HOSTS
    assert "https://reclamations.up.railway.app" in prod.CSRF_TRUSTED_ORIGINS
