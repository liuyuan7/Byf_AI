from django.urls import path

from apps.inquiry import views

urlpatterns = [
    path("inq/inquiries", views.inquiries),
    path("inq/inquiries/<int:pk>", views.inquiry_detail),
    path("inq/inquiries/<int:pk>/submit", views.inquiry_submit),
    path("inq/inquiries/<int:pk>/withdraw", views.inquiry_withdraw),
    path("inq/inquiries/<int:pk>/claim", views.inquiry_claim),
    path("inq/inquiries/<int:pk>/release", views.inquiry_release),
    path("inq/inquiries/<int:pk>/cost", views.cost_submit),
    path("inq/inquiries/<int:pk>/cost/withdraw", views.cost_withdraw),
    path("inq/inquiries/<int:pk>/quote", views.quote_submit),
]
