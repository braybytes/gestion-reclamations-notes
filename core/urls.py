from django.urls import path

from . import views

app_name = "core"

urlpatterns = [
    path("", views.home, name="home"),
    path("student/", views.StudentDashboardView.as_view(), name="student_dashboard"),
    path("administration/", views.AdminDashboardView.as_view(), name="admin_dashboard"),
    path("preferences/language/", views.set_language, name="set_language"),
    path("preferences/theme/", views.set_theme, name="set_theme"),
    path("healthz", views.healthz, name="healthz"),
]
