"""Claim signals -> notifications. The signals are sent inside the transition's
transaction, so a notification exists if and only if the transition is committed."""

from django.dispatch import receiver

from accounts.models import User
from claims.models import Claim
from claims.signals import claim_status_changed, claim_submitted

from .models import Notification

STATUS_TYPES = {
    Claim.Status.IN_REVIEW: Notification.Type.CLAIM_IN_REVIEW,
    Claim.Status.ACCEPTED: Notification.Type.CLAIM_ACCEPTED,
    Claim.Status.REJECTED: Notification.Type.CLAIM_REJECTED,
}


def _base_params(claim):
    return {"subject_code": claim.grade.subject.code, "matricule": claim.grade.student.matricule}


@receiver(claim_submitted, dispatch_uid="notifications.claim_submitted")
def notify_admins(sender, claim, actor, **kwargs):
    params = _base_params(claim)
    admins = User.objects.filter(role=User.Role.ADMIN, is_active=True)
    Notification.objects.bulk_create(
        Notification(
            recipient=admin, type=Notification.Type.CLAIM_SUBMITTED, params=params, claim=claim
        )
        for admin in admins
    )


@receiver(claim_status_changed, dispatch_uid="notifications.claim_status_changed")
def notify_student(sender, claim, from_status, to_status, actor, **kwargs):
    kind = STATUS_TYPES.get(to_status)
    if kind is None:
        return
    params = _base_params(claim)
    if to_status == Claim.Status.ACCEPTED:
        params.update(old_value=f"{claim.old_value:.2f}", new_value=f"{claim.new_value:.2f}")
    Notification.objects.create(
        recipient=claim.grade.student.user, type=kind, params=params, claim=claim
    )
