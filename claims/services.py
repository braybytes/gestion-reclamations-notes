"""Claim rules. Views never decide anything themselves: they call these functions.

Strict cycle: submitted -> in_review -> accepted | rejected.
Every transition is transactional, locks the claim row (select_for_update), writes a
StatusHistory entry and emits a signal inside the same transaction.
"""

from __future__ import annotations

from django.core.exceptions import ObjectDoesNotExist, ValidationError
from django.core.files import File
from django.db import transaction
from django.utils import timezone

from academics.services import get_open_claim_term
from accounts.models import User
from core.i18n import t
from grades.fields import parse_grade
from grades.models import Grade

from .files import clean_original_name, validate_attachments
from .models import REASON_MAX, REASON_MIN, Attachment, Claim, StatusHistory
from .signals import claim_status_changed, claim_submitted

RESPONSE_MIN = 10

TRANSITIONS = {
    Claim.Status.SUBMITTED: {Claim.Status.IN_REVIEW},
    Claim.Status.IN_REVIEW: {Claim.Status.ACCEPTED, Claim.Status.REJECTED},
    Claim.Status.ACCEPTED: set(),
    Claim.Status.REJECTED: set(),
}


class ClaimError(ValidationError):
    """Business rule violation; ``code`` tells which rule."""


def _error(code: str, **params) -> ClaimError:
    return ClaimError(t(f"claims.errors.{code}", **params), code=code)


# --- Eligibility -----------------------------------------------------------------


def has_claim(grade: Grade) -> bool:
    try:
        grade.claim  # noqa: B018 - reverse one-to-one access
    except ObjectDoesNotExist:
        return False
    return True


def eligibility_error(grade: Grade, open_term) -> str | None:
    """Return why ``grade`` cannot be claimed now (an error code), or None if it can.

    ``open_term`` must come from :func:`academics.services.get_open_claim_term`.
    """
    if has_claim(grade):
        return "already_claimed"
    if open_term is None:
        return "window_closed"
    if grade.academic_year_id != open_term.academic_year_id:
        return "wrong_year"
    if grade.subject.term_rank != open_term.rank:
        return "wrong_term"
    return None


# --- Submission ------------------------------------------------------------------


def submit_claim(*, user: User, grade_id: int, reason: str, files=(), now=None) -> Claim:
    reason = (reason or "").strip()
    saved_files: list[Attachment] = []
    try:
        with transaction.atomic():
            grade = (
                Grade.objects.select_for_update(of=("self",))
                .select_related("student__user", "subject", "academic_year")
                .filter(pk=grade_id)
                .first()
            )
            # Same answer for "does not exist" and "not yours": no information leak.
            if grade is None or user.role != User.Role.STUDENT or grade.student.user_id != user.pk:
                raise _error("not_found")
            if not REASON_MIN <= len(reason) <= REASON_MAX:
                raise _error("reason_length", min=REASON_MIN, max=REASON_MAX)
            open_term = get_open_claim_term(now)
            code = eligibility_error(grade, open_term)
            if code:
                raise _error(code)
            uploads = validate_attachments(files)

            claim = Claim.objects.create(
                grade=grade,
                term=open_term,
                reason=reason,
                status=Claim.Status.SUBMITTED,
                submitted_at=now or timezone.now(),
            )
            for upload, _extension, content_type in uploads:
                name = clean_original_name(upload.name)
                attachment = Attachment(
                    claim=claim, original_name=name, content_type=content_type, size=upload.size
                )
                attachment.file.save(name, File(upload), save=False)
                saved_files.append(attachment)
                attachment.save()
            StatusHistory.objects.create(
                claim=claim, from_status="", to_status=Claim.Status.SUBMITTED, actor=user
            )
            claim_submitted.send(sender=Claim, claim=claim, actor=user)
    except Exception:
        for attachment in saved_files:  # the rows were rolled back: remove the files too
            attachment.file.storage.delete(attachment.file.name)
        raise
    return claim


# --- Admin transitions -----------------------------------------------------------


def _require_admin(actor: User) -> None:
    if actor.role != User.Role.ADMIN or not actor.is_active:
        raise _error("forbidden")


def _transition(claim: Claim, to_status: str, actor: User, comment: str = "") -> None:
    """Save the claim in its new status, record the history entry, emit the signal."""
    from_status = claim.status
    if to_status not in TRANSITIONS[from_status]:
        raise _error("invalid_transition")
    claim.status = to_status
    claim.save()
    StatusHistory.objects.create(
        claim=claim, from_status=from_status, to_status=to_status, actor=actor, comment=comment
    )
    claim_status_changed.send(
        sender=Claim, claim=claim, from_status=from_status, to_status=to_status, actor=actor
    )


def _locked_claim(claim_id: int) -> Claim:
    claim = (
        Claim.objects.select_for_update(of=("self",))
        .select_related("grade__student__user", "grade__subject__program")
        .filter(pk=claim_id)
        .first()
    )
    if claim is None:
        raise _error("not_found")
    return claim


def take_in_review(*, actor: User, claim_id: int) -> Claim:
    _require_admin(actor)
    with transaction.atomic():
        claim = _locked_claim(claim_id)
        if claim.status != Claim.Status.SUBMITTED:
            raise _error("invalid_transition")
        _transition(claim, Claim.Status.IN_REVIEW, actor)
    return claim


def decide(*, actor: User, claim_id: int, accept: bool, response: str, new_value=None) -> Claim:
    """Accept (with a new grade, different from the old one) or reject; response required."""
    _require_admin(actor)
    response = (response or "").strip()
    if len(response) < RESPONSE_MIN:
        raise _error("response_length", min=RESPONSE_MIN)
    with transaction.atomic():
        claim = _locked_claim(claim_id)
        if claim.status != Claim.Status.IN_REVIEW:
            raise _error("invalid_transition")
        if accept:
            if new_value is None or new_value == "":
                raise _error("new_value_required")
            value = parse_grade(new_value)
            grade = Grade.objects.select_for_update().get(pk=claim.grade_id)
            if value == grade.value:
                raise _error("same_value")
            claim.old_value, claim.new_value = grade.value, value
            grade.value = value
            grade._history_user = actor
            grade.save(update_fields=["value", "updated_at"])
            to_status = Claim.Status.ACCEPTED
        else:
            to_status = Claim.Status.REJECTED
        claim.admin_response = response
        claim.decided_at = timezone.now()
        claim.decided_by = actor
        _transition(claim, to_status, actor, comment=response)
    return claim
