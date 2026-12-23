from django.urls import path

from apps.product import views

urlpatterns = [
    path("families", views.families),
    path("families/<int:pk>", views.family_detail),
    path("families/<int:pk>/fields", views.family_fields),
    path("products", views.products),
    path("products/<int:pk>", views.product_detail),
]
