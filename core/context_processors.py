from django.conf import settings

from .preferences import resolve_language, resolve_theme


def ui_preferences(request):
    return {
        "lang": getattr(request, "lang", None) or resolve_language(request),
        "theme": getattr(request, "theme", None) or resolve_theme(request),
        "supported_languages": settings.SUPPORTED_LANGUAGES,
    }
