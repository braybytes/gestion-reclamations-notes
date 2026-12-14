"""Unread notification count, rendered in the header on every page."""


def unread_notifications(request):
    user = getattr(request, "user", None)
    if not user or not user.is_authenticated:
        return {}
    from .models import Notification

    return {"unread_notifications": Notification.objects.for_user(user).unread().count()}
