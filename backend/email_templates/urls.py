from django.urls import path

from email_templates import views

app_name = "api_email_templates"

urlpatterns = [
    path("", views.EmailTemplateListView.as_view(), name="list"),
    path("<uid:pk>/", views.EmailTemplateDetailView.as_view(), name="detail"),
]
