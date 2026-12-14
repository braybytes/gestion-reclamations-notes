from django.urls import path

from . import views

app_name = "academics"

urlpatterns = [
    path("years/", views.YearListView.as_view(), name="year_list"),
    path("years/new/", views.YearFormView.as_view(), name="year_create"),
    path("years/<int:pk>/edit/", views.YearFormView.as_view(), name="year_update"),
    path("years/<int:pk>/delete/", views.YearDeleteView.as_view(), name="year_delete"),
    path(
        "years/<int:pk>/set-current/", views.YearSetCurrentView.as_view(), name="year_set_current"
    ),
    path("programs/", views.ProgramListView.as_view(), name="program_list"),
    path("programs/new/", views.ProgramCreateView.as_view(), name="program_create"),
    path("programs/<int:pk>/edit/", views.ProgramUpdateView.as_view(), name="program_update"),
    path("programs/<int:pk>/delete/", views.ProgramDeleteView.as_view(), name="program_delete"),
    path("subjects/", views.SubjectListView.as_view(), name="subject_list"),
    path("subjects/new/", views.SubjectCreateView.as_view(), name="subject_create"),
    path("subjects/<int:pk>/edit/", views.SubjectUpdateView.as_view(), name="subject_update"),
    path("subjects/<int:pk>/delete/", views.SubjectDeleteView.as_view(), name="subject_delete"),
]
