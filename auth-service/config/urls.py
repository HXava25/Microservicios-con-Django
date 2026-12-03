from django.urls import include, path

from api import views


urlpatterns = [
    path("", include("django_prometheus.urls")),
    path("health/", views.health, name="health"),
    path("health/live/", views.liveness, name="liveness"),
    path("api/token/", views.issue_token, name="issue-token"),
    path("api/verify/", views.verify_token, name="verify-token"),
]
