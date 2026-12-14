import pytest

from accounts.models import User

PASSWORD = "Sable-test-2026"


@pytest.fixture
def password():
    return PASSWORD


@pytest.fixture
def admin_user(db):
    return User.objects.create_superuser("admin@example.test", PASSWORD)


@pytest.fixture
def student(db):
    return User.objects.create_user("21L0042", PASSWORD, role=User.Role.STUDENT)


@pytest.fixture(autouse=True)
def _fast_password_hashing(settings):
    settings.PASSWORD_HASHERS = [
        "django.contrib.auth.hashers.MD5PasswordHasher",
        "accounts.hashers.TemporaryPasswordHasher",
    ]


@pytest.fixture(autouse=True)
def _reset_language():
    from core import i18n

    i18n.set_language("fr")
    yield
    i18n.set_language("fr")


@pytest.fixture(autouse=True)
def _private_media(settings, tmp_path):
    settings.PRIVATE_MEDIA_ROOT = tmp_path / "private_media"


@pytest.fixture(autouse=True)
def _memory_cache(settings):
    settings.CACHES = {
        "default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache", "LOCATION": "tests"}
    }
    from django.core.cache import cache

    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def program(db):
    from academics.models import Program

    return Program.objects.create(code="INF", name="Informatique")


@pytest.fixture
def year(db):
    from academics.tests.factories import make_year

    return make_year(current=True)


@pytest.fixture
def student_profile(db, program, password):
    from accounts.models import Student

    user = User.objects.create_user("22L0100", password, role=User.Role.STUDENT)
    return Student.objects.create(
        user=user, last_name="Ngono", first_name="Paul", program=program, level=3
    )


@pytest.fixture
def admin_client(client, admin_user):
    client.force_login(admin_user)
    return client
