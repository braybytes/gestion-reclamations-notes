from django.urls import path

from . import import_views as views

app_name = "imports"

urlpatterns = [
    path("", views.ImportIndexView.as_view(), name="index"),
    path("credentials/<str:token>/", views.CredentialsDownloadView.as_view(), name="credentials"),
    path("<slug:kind>/", views.ImportUploadView.as_view(), name="upload"),
    path("<slug:kind>/template.csv", views.TemplateDownloadView.as_view(), name="template"),
    path("<slug:kind>/confirm/", views.ImportConfirmView.as_view(), name="confirm"),
]
