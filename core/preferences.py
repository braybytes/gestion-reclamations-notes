"""Resolution and persistence of the UI language and theme (server-side cookies)."""

from django.conf import settings

from .i18n import normalize_language

LANG_COOKIE = "lang"
THEME_COOKIE = "theme"
COOKIE_MAX_AGE = 60 * 60 * 24 * 365


def normalize_theme(value: str | None) -> str | None:
    if value and value in settings.SUPPORTED_THEMES:
        return value
    return None


def resolve_language(request) -> str:
    user = getattr(request, "user", None)
    if user is not None and user.is_authenticated:
        lang = normalize_language(getattr(user, "language", None))
        if lang:
            return lang
    return normalize_language(request.COOKIES.get(LANG_COOKIE)) or settings.DEFAULT_LANGUAGE


def resolve_theme(request) -> str:
    return normalize_theme(request.COOKIES.get(THEME_COOKIE)) or settings.DEFAULT_THEME


def set_preference_cookie(response, name: str, value: str) -> None:
    """Preference cookies are only read by the server, hence HttpOnly."""
    response.set_cookie(
        name,
        value,
        max_age=COOKIE_MAX_AGE,
        httponly=True,
        samesite="Lax",
        secure=settings.SESSION_COOKIE_SECURE,
    )
