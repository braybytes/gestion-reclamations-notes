"""Grade claims, their attachments and their immutable status history."""

import uuid
from pathlib import Path

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.files.storage import FileSystemStorage
from django.db import models
from django.db.models import Q
from django.db.models.functions import Length
from django.db.models.lookups import GreaterThanOrEqual, LessThanOrEqual
from django.utils import timezone

from core.i18n import t, t_lazy

REASON_MIN = 20
REASON_MAX = 2000


class PrivateStorage(FileSystemStorage):
    """Outside STATIC/MEDIA: files are only reachable through an access-checked view.

    The root is read from settings on every access (so it follows overrides) and the
    storage has no public URL at all.
    """

    @property
    def base_location(self):
        return str(settings.PRIVATE_MEDIA_ROOT)

    @property
    def location(self):
        return str(Path(settings.PRIVATE_MEDIA_ROOT).resolve())

    def url(self, name):
        raise NotImplementedError("Private files have no public URL.")


def private_storage():
    return PrivateStorage()


def attachment_path(instance, filename):
    return f"claims/{uuid.uuid4().hex}{Path(filename).suffix.lower()}"


class Claim(models.Model):
    class Status(models.TextChoices):
        SUBMITTED = "submitted", t_lazy("claims.status.submitted")
        IN_REVIEW = "in_review", t_lazy("claims.status.in_review")
        ACCEPTED = "accepted", t_lazy("claims.status.accepted")
        REJECTED = "rejected", t_lazy("claims.status.rejected")

    grade = models.OneToOneField("grades.Grade", on_delete=models.PROTECT, related_name="claim")
    term = models.ForeignKey("academics.Term", on_delete=models.PROTECT, related_name="claims")
    reason = models.TextField()
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.SUBMITTED)
    submitted_at = models.DateTimeField(default=timezone.now)
    decided_at = models.DateTimeField(null=True, blank=True)
    decided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name="+"
    )
    admin_response = models.TextField(blank=True)
    old_value = models.DecimalField(max_digits=4, decimal_places=2, null=True, blank=True)
    new_value = models.DecimalField(max_digits=4, decimal_places=2, null=True, blank=True)

    class Meta:
        ordering = ["submitted_at", "pk"]
        constraints = [
            models.CheckConstraint(
                condition=Q(status__in=["submitted", "in_review", "accepted", "rejected"]),
                name="claims_status_valid",
                violation_error_message=t_lazy("claims.errors.invalid_transition"),
            ),
            models.CheckConstraint(
                condition=GreaterThanOrEqual(Length("reason"), REASON_MIN)
                & LessThanOrEqual(Length("reason"), REASON_MAX),
                name="claims_reason_length",
                violation_error_message=t_lazy("claims.errors.reason_length"),
            ),
            models.CheckConstraint(
                condition=Q(new_value__isnull=True) | Q(new_value__gte=0, new_value__lte=20),
                name="claims_new_value_0_20",
                violation_error_message=t_lazy("grades.errors.range"),
            ),
        ]

    def __str__(self):
        return f"{self.grade.student.matricule} · {self.grade.subject.code}"

    @property
    def is_open(self) -> bool:
        return self.status in (self.Status.SUBMITTED, self.Status.IN_REVIEW)


class Attachment(models.Model):
    claim = models.ForeignKey(Claim, on_delete=models.PROTECT, related_name="attachments")
    file = models.FileField(storage=private_storage, upload_to=attachment_path, max_length=200)
    original_name = models.CharField(max_length=255)
    content_type = models.CharField(max_length=50)
    size = models.PositiveIntegerField()
    uploaded_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["uploaded_at", "pk"]

    def __str__(self):
        return self.original_name


class ImmutableError(ValidationError):
    pass


class StatusHistoryQuerySet(models.QuerySet):
    def update(self, **kwargs):
        raise ImmutableError(t("claims.errors.history_immutable"))

    def delete(self):
        raise ImmutableError(t("claims.errors.history_immutable"))

    def bulk_update(self, *args, **kwargs):
        raise ImmutableError(t("claims.errors.history_immutable"))


class StatusHistory(models.Model):
    """One row per status change (submission included). Never updated nor deleted."""

    claim = models.ForeignKey(Claim, on_delete=models.PROTECT, related_name="history")
    from_status = models.CharField(max_length=20, blank=True, choices=Claim.Status.choices)
    to_status = models.CharField(max_length=20, choices=Claim.Status.choices)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    comment = models.TextField(blank=True)
    created_at = models.DateTimeField(default=timezone.now)

    objects = StatusHistoryQuerySet.as_manager()

    class Meta:
        ordering = ["created_at", "pk"]

    def __str__(self):
        return f"{self.claim_id}: {self.from_status} -> {self.to_status}"

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ImmutableError(t("claims.errors.history_immutable"))
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ImmutableError(t("claims.errors.history_immutable"))
