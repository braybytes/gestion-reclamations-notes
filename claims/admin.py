from django.contrib import admin

from .models import Attachment, Claim, StatusHistory


class ReadOnlyHistoryInline(admin.TabularInline):
    model = StatusHistory
    extra = 0
    can_delete = False
    readonly_fields = ("from_status", "to_status", "actor", "comment", "created_at")

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Claim)
class ClaimAdmin(admin.ModelAdmin):
    list_display = ("grade", "status", "submitted_at", "decided_at")
    list_filter = ("status",)
    inlines = [ReadOnlyHistoryInline]

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Attachment)
class AttachmentAdmin(admin.ModelAdmin):
    list_display = ("original_name", "claim", "content_type", "size")
