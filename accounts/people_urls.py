from django.urls import path

from . import people_views as views

app_name = "people"

urlpatterns = [
    path("students/", views.StudentListView.as_view(), name="student_list"),
    path("students/new/", views.StudentCreateView.as_view(), name="student_create"),
    path("students/<int:pk>/edit/", views.StudentUpdateView.as_view(), name="student_update"),
    path("admins/", views.AdminListView.as_view(), name="admin_list"),
    path("admins/new/", views.AdminCreateView.as_view(), name="admin_create"),
    path(
        "accounts/<int:pk>/reset-password/",
        views.ResetPasswordView.as_view(),
        name="reset_password",
    ),
    path("accounts/<int:pk>/set-active/", views.SetActiveView.as_view(), name="set_active"),
]
