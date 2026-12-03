from django.urls import include, path

from catalog import views


urlpatterns = [
    path("", include("django_prometheus.urls")),
    path("health/", views.health, name="health"),
    path("health/live/", views.liveness, name="liveness"),
    path("api/products/", views.products, name="products"),
    path("api/session/", views.session_info, name="session-info"),
]
