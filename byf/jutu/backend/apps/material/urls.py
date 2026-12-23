from django.urls import path

from apps.material import drawing, views, views_sync

urlpatterns = [
    # 图纸脱敏（权限同材料价格）
    path("drawing/upload", drawing.upload),
    path("drawing/image/<str:sid>/<str:pid>", drawing.get_image),
    path("drawing/finish", drawing.finish),
    path("drawing/download/<str:sid>", drawing.download),
    path("drawing/cleanup", drawing.cleanup),
    path("material/sync/config", views_sync.sync_config),
    path("material/sync/run", views_sync.sync_run),
    path("material/sync/logs", views_sync.sync_logs),
    path("material/sync/mapping", views_sync.sync_mapping),
    path("material/bootstrap", views.bootstrap),
    path("material/export", views.export_json),
    path("material/import", views.import_json),
    path("material/prices", views.price_create),
    path("material/prices/<int:pk>", views.price_delete),
    path("material/quotes", views.quote_create),
    path("material/quotes/<int:pk>/review", views.quote_review),
    path("material/quotes/<int:pk>", views.quote_delete),
    path("material/deals", views.deal_create),
    path("material/deals/<int:pk>", views.deal_delete),
    path("material/routes", views.route_create),
    path("material/routes/<int:pk>", views.route_delete),
]
