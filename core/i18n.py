"""JSON-based internationalisation.

Translations live in ``locales/<lang>.json`` as nested objects and are addressed
with dotted keys (``"auth.login.title"``). The active language is stored in a
context variable set by :class:`core.middleware.LocaleThemeMiddleware`.
"""

from __future__ import annotations

import datetime as dt
import json
from contextvars import ContextVar
from decimal import Decimal
from functools import cache
from pathlib import Path

from django.conf import settings
from django.utils import timezone
from django.utils.functional import lazy

_current_language: ContextVar[str | None] = ContextVar("current_language", default=None)


class MissingTranslationError(KeyError):
    """Raised in strict mode when a translation key does not exist."""


def supported_languages() -> tuple[str, ...]:
    return tuple(settings.SUPPORTED_LANGUAGES)


def default_language() -> str:
    return settings.DEFAULT_LANGUAGE


def normalize_language(value: str | None) -> str | None:
    """Return ``value`` if it is a supported language, else ``None``."""
    if value and value in supported_languages():
        return value
    return None


def set_language(lang: str) -> None:
    _current_language.set(normalize_language(lang) or default_language())


def get_language() -> str:
    return _current_language.get() or default_language()


def _flatten(data: dict, prefix: str = "") -> dict[str, str]:
    flat: dict[str, str] = {}
    for key, value in data.items():
        full_key = f"{prefix}.{key}" if prefix else key
        if isinstance(value, dict):
            flat.update(_flatten(value, full_key))
        else:
            flat[full_key] = value
    return flat


def locale_path(lang: str) -> Path:
    return Path(settings.LOCALES_DIR) / f"{lang}.json"


@cache
def load_catalog(lang: str) -> dict[str, str]:
    """Load and flatten one locale file (cached for the process lifetime)."""
    with locale_path(lang).open(encoding="utf-8") as fh:
        return _flatten(json.load(fh))


def clear_cache() -> None:
    load_catalog.cache_clear()


def _is_strict() -> bool:
    return bool(getattr(settings, "I18N_STRICT", settings.DEBUG))


def t(key: str, lang: str | None = None, **params) -> str:
    """Translate ``key`` into ``lang`` (or the active language).

    Strict mode (development) raises :class:`MissingTranslationError` on a missing
    key; otherwise the French catalogue is used as fallback, then the key itself.
    """
    lang = normalize_language(lang) or get_language()
    catalog = load_catalog(lang)
    if key in catalog:
        text = catalog[key]
    elif _is_strict():
        raise MissingTranslationError(f"Missing translation key '{key}' for language '{lang}'")
    else:
        text = load_catalog(default_language()).get(key, key)
    if params:
        text = text.format(**params)
    return text


# Evaluated when rendered, so it follows the language of the current request.
t_lazy = lazy(t, str)


# --- Locale-aware formatting -------------------------------------------------


def format_number(value, decimals: int = 2, lang: str | None = None) -> str:
    """Format a number with the decimal/thousands separators of ``lang``."""
    if value is None or value == "":
        return ""
    lang = normalize_language(lang) or get_language()
    number = Decimal(str(value))
    raw = f"{number:,.{decimals}f}"  # "1,234.50"
    integer, _, fraction = raw.partition(".")
    integer = integer.replace(",", t("format.thousands_separator", lang=lang))
    if not fraction:
        return integer
    return f"{integer}{t('format.decimal_separator', lang=lang)}{fraction}"


def format_date(value, lang: str | None = None, with_time: bool = False) -> str:
    """Format a date/datetime in long form for ``lang`` (local time zone)."""
    if value is None or value == "":
        return ""
    lang = normalize_language(lang) or get_language()
    if isinstance(value, dt.datetime):
        if timezone.is_aware(value):
            value = timezone.localtime(value)
        moment = value
    else:
        moment = dt.datetime.combine(value, dt.time())
    text = t(
        "format.date_long",
        lang=lang,
        day=moment.day,
        month=t(f"format.months.{moment.month}", lang=lang),
        year=moment.year,
    )
    if with_time:
        text = t(
            "format.datetime_long",
            lang=lang,
            date=text,
            hour=f"{moment.hour:02d}",
            minute=f"{moment.minute:02d}",
        )
    return text


def _plural(key: str, n: int, lang: str) -> str:
    return t(f"{key}_{'one' if n == 1 else 'other'}", lang=lang, n=n)


def format_relative(value, lang: str | None = None, now=None) -> str:
    """ "just now", "5 minutes ago"… up to 7 days, then the long date (in ``lang``)."""
    if value is None:
        return ""
    lang = normalize_language(lang) or get_language()
    now = now or timezone.now()
    seconds = max(0, int((now - value).total_seconds()))
    if seconds < 60:
        return t("format.relative.just_now", lang=lang)
    if seconds < 3600:
        return _plural("format.relative.minutes", seconds // 60, lang)
    if seconds < 86400:
        return _plural("format.relative.hours", seconds // 3600, lang)
    if seconds < 7 * 86400:
        return _plural("format.relative.days", seconds // 86400, lang)
    return format_date(value, lang=lang)
