from django.contrib import admin
from simple_history.admin import SimpleHistoryAdmin

from .models import Grade


@admin.register(Grade)
class GradeAdmin(SimpleHistoryAdmin):
    list_display = ("student", "subject", "academic_year", "value")
    list_filter = ("academic_year",)
