"""Cross-cutting models: the CSV import journal."""

from django.conf import settings
from django.db import models

from core.i18n import t_lazy


class ImportLog(models.Model):
    class Kind(models.TextChoices):
        SUBJECTS = "subjects", t_lazy("imports.kinds.subjects")
        STUDENTS = "students", t_lazy("imports.kinds.students")
        GRADES = "grades", t_lazy("imports.kinds.grades")

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    kind = models.CharField(max_length=20, choices=Kind.choices)
    filename = models.CharField(max_length=255)
    row_count = models.PositiveIntegerField()
    details = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.kind} · {self.filename}"
