import datetime as dt
import json
from pathlib import Path

import pytest
from django.conf import settings
from django.template import Context, Template

from core import i18n
from core.i18n import MissingTranslationError, format_date, format_number, t


def _keys(lang):
    path = Path(settings.LOCALES_DIR) / f"{lang}.json"
    return set(i18n._flatten(json.loads(path.read_text(encoding="utf-8"))))


def test_locales_have_exactly_the_same_keys():
    fr, en = _keys("fr"), _keys("en")
    assert fr - en == set(), f"Keys missing from en.json: {sorted(fr - en)}"
    assert en - fr == set(), f"Keys missing from fr.json: {sorted(en - fr)}"


def test_translate_with_explicit_language_and_params():
    assert t("app.name", lang="fr") != t("app.name", lang="en")
    assert "8" in t("auth.password_change.too_short", lang="en", min_length=8)


def test_missing_key_raises_in_strict_mode(settings):
    settings.I18N_STRICT = True
    with pytest.raises(MissingTranslationError):
        t("does.not.exist")


def test_missing_key_falls_back_to_french_in_lenient_mode(settings, tmp_path):
    settings.I18N_STRICT = False
    (tmp_path / "fr.json").write_text('{"only": {"fr": "Seulement FR"}}', encoding="utf-8")
    (tmp_path / "en.json").write_text("{}", encoding="utf-8")
    settings.LOCALES_DIR = tmp_path
    i18n.clear_cache()
    try:
        assert t("only.fr", lang="en") == "Seulement FR"
        assert t("absent.everywhere", lang="en") == "absent.everywhere"
    finally:
        i18n.clear_cache()


def test_number_formatting_follows_language():
    assert format_number(12.5, 2, lang="fr") == "12,50"
    assert format_number(12.5, 2, lang="en") == "12.50"
    assert format_number(1234.5, 1, lang="fr") == "1 234,5"
    assert format_number(1234.5, 1, lang="en") == "1,234.5"


def test_date_formatting_follows_language():
    day = dt.date(2026, 12, 14)
    assert format_date(day, lang="fr") == "14 décembre 2026"
    assert format_date(day, lang="en") == "December 14, 2026"


def test_template_tag_and_filters():
    i18n.set_language("en")
    html = Template('{% t "auth.login.title" %}|{{ v|fmt_number:2 }}').render(Context({"v": 3}))
    assert html == "Sign in|3.00"


def test_no_browser_storage_api_in_project_code():
    root = Path(settings.BASE_DIR)
    forbidden = ("local" + "Storage", "session" + "Storage")
    offenders = []
    for folder in (
        "templates",
        "assets",
        "static/js",
        "core",
        "accounts",
        "academics",
        "grades",
        "claims",
        "notifications",
        "config",
    ):
        for path in (root / folder).rglob("*"):
            if path.suffix in {".py", ".html", ".js", ".css"} and path.is_file():
                text = path.read_text(encoding="utf-8")
                offenders += [f"{path}: {w}" for w in forbidden if w in text]
    assert offenders == []
