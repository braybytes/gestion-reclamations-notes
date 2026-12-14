from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST
from django.views.generic import ListView

from .models import Notification

HTMX_STOP_POLLING = 286


class NotificationListView(LoginRequiredMixin, ListView):
    template_name = "notifications/list.html"
    context_object_name = "notifications"
    paginate_by = 20

    def get_queryset(self):
        return Notification.objects.for_user(self.request.user)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["nav_section"] = "notifications"
        return context


@login_required
@require_GET
def open_notification(request, pk):
    """Mark as read (own notifications only) and go to the claim."""
    notification = get_object_or_404(Notification, pk=pk, recipient=request.user)
    if notification.read_at is None:
        Notification.objects.filter(pk=notification.pk, read_at__isnull=True).update(
            read_at=timezone.now()
        )
    return redirect(notification.target_url())


@login_required
@require_POST
def mark_all_read(request):
    Notification.objects.for_user(request.user).unread().update(read_at=timezone.now())
    return redirect("notifications:list")


@require_GET
def unread_count(request):
    """HTMX fragment polled every 60 s by the header. 286 stops polling once logged out."""
    if not request.user.is_authenticated:
        return HttpResponse(status=HTMX_STOP_POLLING)
    count = Notification.objects.for_user(request.user).unread().count()
    response = render(
        request, "notifications/partials/header_link.html", {"unread_notifications": count}
    )
    response["Cache-Control"] = "no-store"
    return response
