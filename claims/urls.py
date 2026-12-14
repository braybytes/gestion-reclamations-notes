from django.urls import path

from . import views

app_name = "claims"

urlpatterns = [
    path("student/grades/", views.StudentGradesView.as_view(), name="student_grades"),
    path("student/grades/<int:grade_id>/claim/", views.ClaimCreateView.as_view(), name="create"),
    path("student/claims/", views.StudentClaimListView.as_view(), name="student_list"),
    path("student/claims/<int:pk>/", views.StudentClaimDetailView.as_view(), name="student_detail"),
    path("administration/claims/", views.AdminClaimListView.as_view(), name="admin_list"),
    path(
        "administration/claims/<int:pk>/", views.AdminClaimDetailView.as_view(), name="admin_detail"
    ),
    path(
        "administration/claims/<int:pk>/<slug:action>/",
        views.AdminClaimActionView.as_view(),
        name="admin_action",
    ),
    path("claims/attachments/<int:pk>/", views.attachment_download, name="attachment"),
]
