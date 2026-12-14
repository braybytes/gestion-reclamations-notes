import pytest
from django.urls import reverse


@pytest.mark.django_db
def test_dark_theme_is_default(client):
    html = client.get(reverse("accounts:login")).content.decode()
    assert '<html lang="fr" data-theme="dark">' in html


@pytest.mark.django_db
def test_theme_cookie_is_rendered_server_side(client):
    client.cookies["theme"] = "light"
    html = client.get(reverse("accounts:login")).content.decode()
    assert 'data-theme="light"' in html


@pytest.mark.django_db
def test_set_theme_persists_in_cookie(client):
    response = client.post(
        reverse("core:set_theme"), {"theme": "light", "next": "/accounts/login/"}
    )
    assert response.status_code == 302
    assert response.url == "/accounts/login/"
    cookie = response.cookies["theme"]
    assert cookie.value == "light"
    assert cookie["httponly"] and cookie["samesite"] == "Lax"


@pytest.mark.django_db
def test_invalid_theme_and_external_redirect_are_ignored(client):
    response = client.post(
        reverse("core:set_theme"), {"theme": "pink", "next": "https://evil.test/"}
    )
    assert response.url == "/"
    assert "theme" not in response.cookies


@pytest.mark.django_db
def test_visitor_language_cookie(client):
    response = client.post(reverse("core:set_language"), {"language": "en"})
    assert response.cookies["lang"].value == "en"
    html = client.get(reverse("accounts:login")).content.decode()
    assert '<html lang="en"' in html and "Sign in" in html


@pytest.mark.django_db
def test_signed_in_language_is_stored_on_profile(client, student):
    client.force_login(student)
    client.post(reverse("core:set_language"), {"language": "en"})
    student.refresh_from_db()
    assert student.language == "en"
    # Profile wins over a stale visitor cookie.
    client.cookies["lang"] = "fr"
    html = client.get(reverse("core:student_dashboard")).content.decode()
    assert '<html lang="en"' in html


def test_preferences_require_post(client):
    assert client.get(reverse("core:set_theme")).status_code == 405
