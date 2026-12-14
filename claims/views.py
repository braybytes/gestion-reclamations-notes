"""Claim screens. Every object is looked up through its owner (no IDOR)."""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Count
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views import View
from django.views.generic import DetailView, ListView, TemplateView

from academics.services import get_current_year, get_open_claim_term
from accounts.models import User
from core.i18n import t
from core.views_mixins import AdminOnlyMixin, HtmxPartialMixin, StudentOnlyMixin
from grades.models import Grade

from . import services
from .forms import AcceptForm, AdminClaimFilterForm, ClaimForm, RejectForm
from .models import Attachment, Claim

CLAIM_RELATED = (
    "grade__student__user",
    "grade__student__program",
    "grade__subject__program",
    "grade__academic_year",
    "term",
)


# --- Student ---------------------------------------------------------------------


class StudentGradesView(StudentOnlyMixin, TemplateView):
    template_name = "claims/student_grades.html"
    nav_section = "my_grades"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        profile = getattr(self.request.user, "student_profile", None)
        year = get_current_year()
        open_term = get_open_claim_term()
        sections = {1: [], 2: []}
        if profile and year:
            grades = (
                Grade.objects.filter(student=profile, academic_year=year)
                .select_related("subject__program", "claim")
                .order_by("subject__cursus_semester", "subject__number")
            )
            for grade in grades:
                error = services.eligibility_error(grade, open_term)
                claim = grade.claim if error == "already_claimed" else None
                sections[grade.subject.term_rank].append(
                    {"grade": grade, "error": error, "claim": claim}
                )
        context.update(
            profile=profile,
            year=year,
            open_term=open_term,
            sections=[{"rank": rank, "rows": rows} for rank, rows in sections.items()],
        )
        return context


def _own_grade(request, grade_id):
    return get_object_or_404(
        Grade.objects.select_related("subject__program", "academic_year"),
        pk=grade_id,
        student__user=request.user,
    )


class ClaimCreateView(StudentOnlyMixin, View):
    template_name = "claims/claim_form.html"

    def render_form(self, grade, form):
        return render(
            self.request,
            self.template_name,
            {"grade": grade, "form": form, "nav_section": "my_grades"},
        )

    def get(self, request, grade_id):
        grade = _own_grade(request, grade_id)
        error = services.eligibility_error(grade, get_open_claim_term())
        if error:
            messages.error(request, t(f"claims.errors.{error}"))
            return redirect("claims:student_grades")
        return self.render_form(grade, ClaimForm())

    def post(self, request, grade_id):
        grade = _own_grade(request, grade_id)
        form = ClaimForm(request.POST, request.FILES)
        if not form.is_valid():
            return self.render_form(grade, form)
        try:
            claim = services.submit_claim(
                user=request.user,
                grade_id=grade.pk,
                reason=form.cleaned_data["reason"],
                files=form.cleaned_data["attachments"],
            )
        except services.ClaimError as exc:
            if exc.code == "not_found":
                raise Http404 from exc
            form.add_error(None, exc.messages[0])
            return self.render_form(grade, form)
        except services.ValidationError as exc:  # attachment errors
            for message in exc.messages:
                form.add_error("attachments", message)
            return self.render_form(grade, form)
        messages.success(request, t("claims.messages.submitted", code=grade.subject.code))
        return redirect("claims:student_detail", pk=claim.pk)


class StudentClaimListView(StudentOnlyMixin, ListView):
    template_name = "claims/student_claim_list.html"
    context_object_name = "claims"
    nav_section = "my_claims"

    def get_queryset(self):
        return (
            Claim.objects.filter(grade__student__user=self.request.user)
            .select_related(*CLAIM_RELATED)
            .order_by("-submitted_at")
        )


class StudentClaimDetailView(StudentOnlyMixin, DetailView):
    template_name = "claims/student_claim_detail.html"
    context_object_name = "claim"
    nav_section = "my_claims"

    def get_queryset(self):
        return Claim.objects.filter(grade__student__user=self.request.user).select_related(
            *CLAIM_RELATED
        )


# --- Admin -----------------------------------------------------------------------


class AdminClaimListView(AdminOnlyMixin, HtmxPartialMixin, ListView):
    template_name = "claims/admin_list.html"
    partial_template_name = "claims/partials/admin_table.html"
    context_object_name = "claims"
    paginate_by = 50
    nav_section = "claims"

    def get_queryset(self):
        self.filter_form = AdminClaimFilterForm(self.request.GET or None)
        queryset = Claim.objects.select_related(*CLAIM_RELATED).order_by("submitted_at", "pk")
        return self.filter_form.filter(queryset)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        counts = dict(Claim.objects.values_list("status").annotate(n=Count("pk")))
        context["counters"] = [
            (label, counts.get(value, 0)) for value, label in Claim.Status.choices
        ]
        context["filter_form"] = self.filter_form
        context["is_filtered"] = bool(self.request.GET)
        return context


def _admin_body_context(claim, accept_form=None, reject_form=None, action_error=None):
    return {
        "claim": claim,
        "history": claim.history.select_related("actor"),
        "accept_form": accept_form or AcceptForm(),
        "reject_form": reject_form or RejectForm(),
        "action_error": action_error,
        "nav_section": "claims",
    }


def _admin_claim(pk):
    return get_object_or_404(Claim.objects.select_related(*CLAIM_RELATED), pk=pk)


class AdminClaimDetailView(AdminOnlyMixin, View):
    def get(self, request, pk):
        return render(request, "claims/admin_detail.html", _admin_body_context(_admin_claim(pk)))


class AdminClaimActionView(AdminOnlyMixin, View):
    """take / accept / reject. HTMX requests get the refreshed panel back."""

    http_method_names = ["post"]

    def post(self, request, pk, action):
        if action not in ("take", "accept", "reject"):
            raise Http404
        claim = _admin_claim(pk)
        accept_form = AcceptForm(request.POST) if action == "accept" else None
        reject_form = RejectForm(request.POST) if action == "reject" else None
        form = accept_form or reject_form
        error = None
        if form is not None and not form.is_valid():
            error = t("validation.form_error_summary")
        else:
            try:
                if action == "take":
                    services.take_in_review(actor=request.user, claim_id=claim.pk)
                else:
                    services.decide(
                        actor=request.user,
                        claim_id=claim.pk,
                        accept=action == "accept",
                        response=form.cleaned_data["response"],
                        new_value=form.cleaned_data.get("new_value"),
                    )
            except services.ValidationError as exc:
                error = exc.messages[0]
        if error is None:
            key = {
                "take": "claims.messages.taken",
                "accept": "claims.messages.accepted",
                "reject": "claims.messages.rejected",
            }[action]
            if not request.headers.get("HX-Request"):
                messages.success(request, t(key))
                return redirect("claims:admin_detail", pk=claim.pk)
            context = _admin_body_context(_admin_claim(pk))
            context["action_success"] = t(key)
            return render(request, "claims/partials/admin_body.html", context)
        context = _admin_body_context(_admin_claim(pk), accept_form, reject_form, error)
        template = (
            "claims/partials/admin_body.html"
            if request.headers.get("HX-Request")
            else "claims/admin_detail.html"
        )
        return render(request, template, context)


# --- Attachments -----------------------------------------------------------------


@login_required
def attachment_download(request, pk):
    """Owner student or admin only; same 404 otherwise (no information leak)."""
    attachment = get_object_or_404(
        Attachment.objects.select_related("claim__grade__student"), pk=pk
    )
    user = request.user
    owner_id = attachment.claim.grade.student.user_id
    if not (user.role == User.Role.ADMIN or user.pk == owner_id):
        raise Http404
    response = FileResponse(
        attachment.file.open("rb"),
        as_attachment=True,
        filename=attachment.original_name,
        content_type=attachment.content_type,
    )
    response["X-Content-Type-Options"] = "nosniff"
    response["Cache-Control"] = "private, no-store"
    return response
