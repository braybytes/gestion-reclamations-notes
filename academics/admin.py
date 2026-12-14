"""Technical Django admin registration (business screens live under /administration/)."""

from django.contrib import admin

from .models import AcademicYear, Program, Subject, Term


class TermInline(admin.TabularInline):
    model = Term
    extra = 0
    max_num = 2


@admin.register(AcademicYear)
class AcademicYearAdmin(admin.ModelAdmin):
    list_display = ("label", "start_date", "end_date", "is_current")
    inlines = [TermInline]


@admin.register(Program)
class ProgramAdmin(admin.ModelAdmin):
    list_display = ("code", "name")


@admin.register(Subject)
class SubjectAdmin(admin.ModelAdmin):
    list_display = ("code", "title", "program", "level", "cursus_semester", "number")
    list_filter = ("program", "level", "cursus_semester")
