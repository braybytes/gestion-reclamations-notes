"""Automated audit of the style guide and i18n rules (docs/DESIGN.md, docs/PROJECT.md)."""

import ast
import json
import re
from pathlib import Path

import pytest
from django.conf import settings

ROOT = Path(settings.BASE_DIR)
APPS = ("core", "accounts", "academics", "grades", "claims", "notifications", "config")
TEMPLATES = sorted((ROOT / "templates").rglob("*.html"))
SOURCE_CSS = ROOT / "assets" / "tailwind" / "input.css"


def python_files():
    for app in APPS:
        for path in (ROOT / app).rglob("*.py"):
            if "migrations" not in path.parts:
                yield path


def flat_keys(lang):
    data = json.loads((ROOT / "locales" / f"{lang}.json").read_text(encoding="utf-8"))
    out = {}

    def walk(node, prefix=""):
        for key, value in node.items():
            if isinstance(value, dict):
                walk(value, f"{prefix}{key}.")
            else:
                out[f"{prefix}{key}"] = value

    walk(data)
    return out


# --- i18n ----------------------------------------------------------------------


def test_fr_en_parity_and_same_placeholders():
    fr, en = flat_keys("fr"), flat_keys("en")
    assert set(fr) == set(en)
    placeholder = re.compile(r"\{(\w+)\}")
    mismatched = [
        k for k in fr if set(placeholder.findall(fr[k])) != set(placeholder.findall(en[k]))
    ]
    assert mismatched == []


def test_every_literal_key_used_in_code_exists():
    keys = set(flat_keys("fr"))
    used = set()
    py_call = re.compile(r"""\bt(?:_lazy)?\(\s*["']([a-z_]+(?:\.[a-z0-9_]+)+)["']""")
    tpl_tag = re.compile(r"""\{%\s*t\s+["']([a-z_]+(?:\.[a-z0-9_]+)+)["']""")
    tpl_with = re.compile(r"""_key=["']([a-z_]+(?:\.[a-z0-9_]+)+)["']""")
    for path in python_files():
        if "tests" not in path.parts:  # tests use deliberately missing keys
            used |= set(py_call.findall(path.read_text(encoding="utf-8")))
    for path in TEMPLATES:
        text = path.read_text(encoding="utf-8")
        used |= set(tpl_tag.findall(text)) | set(tpl_with.findall(text))
    assert sorted(used - keys) == []


def _template_text(source: str) -> str:
    source = re.sub(r"<(script|style)\b.*?</\1>", " ", source, flags=re.S | re.I)
    source = re.sub(r"\{#.*?#\}|\{%.*?%\}|\{\{.*?\}\}", " ", source, flags=re.S)
    source = re.sub(r"<!--.*?-->", " ", source, flags=re.S)
    source = re.sub(r"<[^>]*>", " ", source, flags=re.S)
    return source


def test_no_hardcoded_text_in_templates():
    offenders = []
    for path in TEMPLATES:
        text = _template_text(path.read_text(encoding="utf-8"))
        words = re.findall(r"[A-Za-zÀ-ÖØ-öø-ÿ]{2,}", text)
        if words:
            offenders.append(f"{path.relative_to(ROOT)}: {words[:5]}")
    assert offenders == []


def test_no_hardcoded_attribute_text_in_templates():
    attr = re.compile(r"""\b(?:aria-label|title|placeholder|alt)="([^"{]*[A-Za-zÀ-ÿ]{2,}[^"]*)\"""")
    offenders = [
        f"{p.relative_to(ROOT)}: {m}"
        for p in TEMPLATES
        for m in attr.findall(p.read_text(encoding="utf-8"))
    ]
    assert offenders == []


USER_FACING_KWARGS = {"label", "help_text", "empty_label", "verbose_name", "message"}
USER_FACING_CALLS = {"ValidationError", "success", "error", "warning", "info", "CommandError"}


def _has_words(node):
    return (
        isinstance(node, ast.Constant)
        and isinstance(node.value, str)
        and re.search(r"[A-Za-zÀ-ÿ]{3,}\s", node.value)
    )


def test_no_hardcoded_user_text_in_python():
    offenders = []
    for path in python_files():
        if "tests" in path.parts:
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            name = getattr(node.func, "attr", getattr(node.func, "id", ""))
            if name in USER_FACING_CALLS and any(_has_words(arg) for arg in node.args):
                offenders.append(f"{path.relative_to(ROOT)}:{node.lineno} {name}")
            for keyword in node.keywords:
                if keyword.arg in USER_FACING_KWARGS and _has_words(keyword.value):
                    offenders.append(f"{path.relative_to(ROOT)}:{node.lineno} {keyword.arg}=")
    assert offenders == []


# --- Forbidden visual patterns ---------------------------------------------------

EMOJI = re.compile("[\U0001f000-\U0001faff☀-➿⬀-⯿️]")


def test_no_emoji():
    files = [*TEMPLATES, *(ROOT / "locales").glob("*.json"), *python_files()]
    offenders = [
        str(p.relative_to(ROOT))
        for p in files
        if p != Path(__file__) and EMOJI.search(p.read_text(encoding="utf-8"))
    ]
    assert offenders == []


def test_no_gradient_shadow_or_large_radius():
    css = SOURCE_CSS.read_text(encoding="utf-8")
    css_no_comments = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    assert "gradient" not in css_no_comments
    assert not re.search(r"box-shadow\s*:\s*(?!none)", css_no_comments)
    for value in re.findall(r"(?:border-radius|--radius-[\w-]+)\s*:\s*([^;]+);", css_no_comments):
        if value.strip() in ("initial", "0"):
            continue
        assert int(re.match(r"(\d+)px", value.strip()).group(1)) <= 4, value
    class_attr = re.compile(r'class="([^"]*)"')
    forbidden = re.compile(
        r"(?:^|\s)(?:shadow(?:-\S+)?|bg-gradient\S*|bg-linear\S*|rounded-(?:lg|xl|2xl|3xl|full)|rounded)(?:\s|$)"
    )
    offenders = [
        f"{p.relative_to(ROOT)}: {c}"
        for p in TEMPLATES
        for c in class_attr.findall(p.read_text(encoding="utf-8"))
        if forbidden.search(f" {c} ")
    ]
    assert offenders == []


def test_no_external_resources():
    pattern = re.compile(
        r"""(?:src|href)\s*=\s*["'](?:https?:)?//|url\(\s*["']?(?:https?:)?//|@import\s+url\(\s*["']?https?:""",
        re.I,
    )
    files = [*TEMPLATES, SOURCE_CSS, *(ROOT / "static" / "css").glob("*.css")]
    offenders = [
        str(p.relative_to(ROOT)) for p in files if pattern.search(p.read_text(encoding="utf-8"))
    ]
    assert offenders == []


# --- Accessibility: WCAG AA contrast of the palette ------------------------------


def _palette(theme):
    css = SOURCE_CSS.read_text(encoding="utf-8")
    selector = ':root[data-theme="light"]' if theme == "light" else ':root[data-theme="dark"]'
    block = css.split(selector, 1)[1].split("}", 1)[0]
    return dict(re.findall(r"--sable-([\w-]+):\s*(#[0-9a-fA-F]{6})", block))


def _luminance(hex_color):
    channels = [int(hex_color[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    linear = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def contrast(a, b):
    la, lb = sorted((_luminance(a), _luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


@pytest.mark.parametrize("theme", ["dark", "light"])
@pytest.mark.parametrize("fg", ["ink", "muted", "accent", "ok", "danger"])
@pytest.mark.parametrize("bg", ["bg", "surface"])
def test_text_contrast_wcag_aa(theme, fg, bg):
    palette = _palette(theme)
    assert contrast(palette[fg], palette[bg]) >= 4.5, (theme, fg, bg)


@pytest.mark.parametrize("theme", ["dark", "light"])
def test_button_and_focus_contrast(theme):
    palette = _palette(theme)
    assert contrast(palette["accent-ink"], palette["accent"]) >= 4.5
    # Focus outline (non-text UI component): 3:1 against both backgrounds.
    assert contrast(palette["accent"], palette["bg"]) >= 3
    assert contrast(palette["accent"], palette["surface"]) >= 3


def test_focus_outline_is_2px_accent():
    css = SOURCE_CSS.read_text(encoding="utf-8")
    assert re.search(r":focus-visible\s*\{[^}]*outline:\s*2px solid var\(--color-accent\)", css)


# --- Icons and motion ------------------------------------------------------------


def test_svg_icons_only_from_the_functional_icon_set():
    icons_dir = ROOT / "templates" / "components" / "icons"
    offenders = [
        str(p.relative_to(ROOT))
        for p in TEMPLATES
        if "<svg" in p.read_text(encoding="utf-8") and p.parent != icons_dir
    ]
    assert offenders == []
    for icon in icons_dir.glob("*.html"):
        text = icon.read_text(encoding="utf-8")
        assert 'aria-hidden="true"' in text and 'stroke="currentColor"' in text


def test_motion_is_self_hosted_and_respects_reduced_motion():
    base = (ROOT / "templates" / "base.html").read_text(encoding="utf-8")
    assert "static 'vendor/gsap.min.js'" in base
    motion = (ROOT / "static" / "js" / "motion.js").read_text(encoding="utf-8")
    assert "prefers-reduced-motion: no-preference" in motion
    assert "prefers-reduced-motion: reduce" in (
        ROOT / "static" / "js" / "motion-init.js"
    ).read_text(encoding="utf-8")
    css = SOURCE_CSS.read_text(encoding="utf-8")
    assert "@media (prefers-reduced-motion: no-preference)" in css and "motion-fallback" in css
    gsap_calls = [
        str(p.relative_to(ROOT))
        for p in [*TEMPLATES, *(ROOT / "static" / "js").glob("*.js")]
        if re.search(r"gsap\.\w+\(", p.read_text(encoding="utf-8")) and p.name != "motion.js"
    ]
    assert gsap_calls == []
