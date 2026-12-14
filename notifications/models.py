"""In-app notifications. Only a key and parameters are stored, never translated text:
the message is rendered when displayed, in the reader's language."""

from decimal import Decimal

from django.conf import settings
from django.db import models
from django.urls import reverse
from django.utils import timezone

from core.i18n import format_number, t


class NotificationQuerySet(models.QuerySet):
    def unread(self):
        return self.filter(read_at__isnull=True)

    def for_user(self, user):
        return self.filter(recipient=user)


class Notification(models.Model):
    class Type(models.TextChoices):
        CLAIM_SUBMITTED = "claim_submitted"
        CLAIM_IN_REVIEW = "claim_in_review"
        CLAIM_ACCEPTED = "claim_accepted"
        CLAIM_REJECTED = "claim_rejected"

    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notifications"
    )
    type = models.CharField(max_length=40, choices=Type.choices)
    params = models.JSONField(default=dict, blank=True)
    claim = models.ForeignKey(
        "claims.Claim", on_delete=models.PROTECT, null=True, blank=True, related_name="+"
    )
    created_at = models.DateTimeField(default=timezone.now)
    read_at = models.DateTimeField(null=True, blank=True)

    objects = NotificationQuerySet.as_manager()

    class Meta:
        ordering = [models.F("read_at").asc(nulls_first=True), "-created_at", "-pk"]
        indexes = [models.Index(fields=["recipient", "read_at"], name="notif_recipient_read")]

    def __str__(self):
        return f"{self.recipient_id}: {self.type}"

    @property
    def is_read(self) -> bool:
        return self.read_at is not None

    def render(self, lang: str | None = None) -> str:
        params = dict(self.params)
        for name in ("old_value", "new_value"):
            if params.get(name) not in (None, ""):
                params[name] = format_number(Decimal(str(params[name])), 2, lang=lang)
        return t(f"notifications.types.{self.type}", lang=lang, **params)

    def target_url(self) -> str:
        if self.claim_id is None:
            return reverse("notifications:list")
        if self.type == self.Type.CLAIM_SUBMITTED:
            return reverse("claims:admin_detail", args=[self.claim_id])
        return reverse("claims:student_detail", args=[self.claim_id])
