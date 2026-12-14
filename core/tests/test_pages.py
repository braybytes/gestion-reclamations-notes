import pytest
from django.test import override_settings
from django.urls import reverse


@pytest.mark.django_db
def test_home_redirects_by_role(client, student, admin_user):
    assert client.get("/").status_code == 302
    client.force_login(student)
    assert client.get("/").url == reverse("core:student_dashboard")
    client.force_login(admin_user)
    assert client.get("/").url == reverse("core:admin_dashboard")


@pytest.mark.django_db
def test_role_control_returns_styled_403(client, student):
    client.force_login(student)
    response = client.get(reverse("core:admin_dashboard"))
    assert response.status_code == 403
    assert "Accès non autorisé" in response.content.decode()


@pytest.mark.django_db
def test_admin_dashboard_has_sidebar(client, admin_user):
    client.force_login(admin_user)
    html = client.get(reverse("core:admin_dashboard")).content.decode()
    assert 'aria-label="Navigation administration"' in html
    assert "12,50 / 20" in html


@pytest.mark.django_db
def test_student_dashboard_has_horizontal_nav(client, student):
    client.force_login(student)
    html = client.get(reverse("core:student_dashboard")).content.decode()
    assert 'aria-label="Navigation principale"' in html


@pytest.mark.django_db
@override_settings(DEBUG=False)
def test_styled_404(client):
    response = client.get("/nope/")
    assert response.status_code == 404
    assert "Ressource introuvable" in response.content.decode()


def test_styled_500(rf):
    from core.views import server_error

    response = server_error(rf.get("/"))
    assert response.status_code == 500
    assert "Erreur du serveur" in response.content.decode()
