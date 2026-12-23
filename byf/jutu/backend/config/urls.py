from django.urls import include, path

from apps.core.views_health import health

urlpatterns = [
    path("api/health", health),
    path("api/", include("apps.core.urls")),
    path("api/", include("apps.product.urls")),
    path("api/", include("apps.qc.urls")),
    path("api/", include("apps.inquiry.urls")),
    path("api/", include("apps.material.urls")),
    path("api/", include("apps.notify.urls")),
]
