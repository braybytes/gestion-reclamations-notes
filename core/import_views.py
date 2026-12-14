"""Admin screens of the CSV import engine."""

import secrets

from django.contrib import messages
from django.core.cache import cache
from django.http import Http404, HttpResponse
from django.shortcuts import redirect, render
from django.utils.cache import add_never_cache_headers
from django.views import View
from django.views.generic import ListView

from academics.models import AcademicYear
from core.i18n import t
from core.imports import IMPORTERS, MAX_BYTES, ImportAborted, get_importer_class
from core.models import ImportLog
from core.views_mixins import AdminOnlyMixin

from .import_forms import ImportUploadForm

PENDING_TTL = 10 * 60
CREDENTIALS_TTL = 10 * 60


def _pending_key(token):
    return f"imports:pending:{token}"


def _credentials_key(token):
    return f"imports:credentials:{token}"


def _owner(request) -> dict:
    return {"user_id": request.user.pk, "session_key": request.session.session_key}


def _csv_response(text: str, filename: str) -> HttpResponse:
    response = HttpResponse(text.encode("utf-8"), content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    return response


def _resolve_options(kind, raw_options):
    options = dict(raw_options)
    if kind == "grades":
        options["academic_year"] = AcademicYear.objects.get(pk=options["academic_year"])
    return options


class ImportMixin(AdminOnlyMixin):
    nav_section = "imports"

    def dispatch(self, request, *args, **kwargs):
        kind = kwargs.get("kind")
        if kind is not None and kind not in IMPORTERS:
            raise Http404
        self.kind = kind
        return super().dispatch(request, *args, **kwargs)


class ImportIndexView(ImportMixin, ListView):
    template_name = "imports/index.html"
    context_object_name = "logs"
    paginate_by = 20

    def get_queryset(self):
        return ImportLog.objects.select_related("user")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["kinds"] = [
            {"kind": kind, "columns": get_importer_class(kind).columns} for kind in IMPORTERS
        ]
        return context


class TemplateDownloadView(ImportMixin, View):
    def get(self, request, kind):
        importer = get_importer_class(kind)
        return _csv_response(importer.template_csv(), f"template_{kind}.csv")


class ImportUploadView(ImportMixin, View):
    template_name = "imports/upload.html"

    def render_page(self, form, report=None, token=None, importer=None):
        context = {
            "form": form,
            "kind": self.kind,
            "nav_section": self.nav_section,
            "columns": get_importer_class(self.kind).columns,
        }
        if report is not None:
            context.update(
                report=report,
                token=token,
                preview_columns=importer.preview_columns,
                preview_rows=[
                    (line, importer.preview_values(row)) for line, row in report.valid_rows[:50]
                ],
            )
        return render(self.request, self.template_name, context)

    def get(self, request, kind):
        return self.render_page(ImportUploadForm(kind=kind))

    def post(self, request, kind):
        form = ImportUploadForm(request.POST, request.FILES, kind=kind)
        if not form.is_valid():
            return self.render_page(form)
        upload = form.cleaned_data["file"]
        if upload.size > MAX_BYTES:
            form.add_error("file", t("imports.errors.too_large", max_mb=MAX_BYTES // (1024 * 1024)))
            return self.render_page(form)
        content = upload.read()
        options = form.options()
        importer = get_importer_class(kind)(_resolve_options(kind, options), user=request.user)
        report = importer.validate(content)
        token = None
        if report.ok:
            token = secrets.token_urlsafe(24)
            cache.set(
                _pending_key(token),
                {
                    **_owner(request),
                    "kind": kind,
                    "content": content,
                    "filename": upload.name,
                    "options": options,
                },
                PENDING_TTL,
            )
        return self.render_page(form, report=report, token=token, importer=importer)


class ImportConfirmView(ImportMixin, View):
    http_method_names = ["post"]

    def post(self, request, kind):
        token = request.POST.get("token", "")
        pending = cache.get(_pending_key(token)) if token else None
        if (
            not pending
            or pending["kind"] != kind
            or {k: pending[k] for k in ("user_id", "session_key")} != _owner(request)
        ):
            messages.error(request, t("imports.errors.expired"))
            return redirect("imports:upload", kind=kind)
        cache.delete(_pending_key(token))
        importer = get_importer_class(kind)(
            _resolve_options(kind, pending["options"]), user=request.user
        )
        try:
            summary = importer.run(pending["content"], pending["filename"])
        except ImportAborted as exc:
            view = ImportUploadView(request=request, kind=kind)
            view.kind = kind
            return view.render_page(
                ImportUploadForm(kind=kind), report=exc.report, importer=importer
            )
        messages.success(
            request,
            t(
                "imports.messages.done",
                created=summary.get("created", 0),
                updated=summary.get("updated", 0),
            ),
        )
        if kind == "students":
            cred_token = secrets.token_urlsafe(24)
            cache.set(
                _credentials_key(cred_token),
                {**_owner(request), "rows": summary["credentials"]},
                CREDENTIALS_TTL,
            )
            response = render(
                request,
                "imports/credentials_ready.html",
                {
                    "token": cred_token,
                    "count": len(summary["credentials"]),
                    "nav_section": self.nav_section,
                },
            )
            add_never_cache_headers(response)
            return response
        return redirect("imports:index")


class CredentialsDownloadView(ImportMixin, View):
    """One-shot download of the initial passwords of an import (10 min, same session)."""

    def get(self, request, token):
        key = _credentials_key(token)
        data = cache.get(key)
        if not data or {k: data[k] for k in ("user_id", "session_key")} != _owner(request):
            messages.error(request, t("imports.errors.credentials_gone"))
            return redirect("imports:index")
        cache.delete(key)
        lines = ["matricule;last_name;first_name;password"]
        lines += [";".join(row) for row in data["rows"]]
        response = _csv_response("﻿" + "\r\n".join(lines) + "\r\n", "initial_credentials.csv")
        add_never_cache_headers(response)
        return response
