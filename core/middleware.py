"""Activate the language and theme of each request before views and templates run."""

from django.utils import translation

from . import i18n
from .preferences import resolve_language, resolve_theme


class LocaleThemeMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        lang = resolve_language(request)
        request.lang = lang
        request.theme = resolve_theme(request)
        i18n.set_language(lang)
        # Keeps Django's own strings (admin) aligned with the chosen language.
        translation.activate(lang)
        response = self.get_response(request)
        response.headers.setdefault("Content-Language", lang)
        return response
