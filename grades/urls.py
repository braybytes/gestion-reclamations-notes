from django.urls import path

from . import views

app_name = "grades"

urlpatterns = [
    path("", views.GradeListView.as_view(), name="grade_list"),
    path("new/", views.GradeCreateView.as_view(), name="grade_create"),
    path("<int:pk>/edit/", views.GradeUpdateView.as_view(), name="grade_update"),
    path("<int:pk>/delete/", views.GradeDeleteView.as_view(), name="grade_delete"),
]
