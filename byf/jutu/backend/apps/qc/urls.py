from django.urls import path

from apps.qc import views

urlpatterns = [
    path("qc/docs", views.docs),
    path("qc/pool", views.pool),
    path("qc/docs/<int:pk>", views.doc_detail),
    path("qc/docs/<int:pk>/submit", views.doc_submit),
    path("qc/docs/<int:pk>/withdraw", views.doc_withdraw),
    path("qc/docs/<int:pk>/claim", views.doc_claim),
    path("qc/docs/<int:pk>/release", views.doc_release),
    path("qc/docs/<int:pk>/review", views.doc_review),
]
