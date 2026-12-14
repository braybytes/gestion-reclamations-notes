"""Root URL configuration."""

from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("django-admin/", admin.site.urls),
    path("accounts/", include("accounts.urls")),
    path("administration/academics/", include("academics.urls")),
    path("administration/people/", include("accounts.people_urls")),
    path("administration/grades/", include("grades.urls")),
    path("administration/imports/", include("core.import_urls")),
    path("notifications/", include("notifications.urls")),
    path("", include("claims.urls")),
    path("", include("core.urls")),
]

handler403 = "core.views.permission_denied"
handler404 = "core.views.page_not_found"
handler500 = "core.views.server_error"
