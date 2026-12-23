from django.urls import path

from apps.notify import views

urlpatterns = [
    # 消息中心（全角色）
    path("messages", views.my_messages),
    path("messages/unread-count", views.unread_count),
    path("messages/read-all", views.read_all),
    path("messages/<int:pk>", views.message_detail),
    path("messages/<int:pk>/read", views.message_detail),
    # 后台：通知设置
    path("admin/notify/scenes", views.scenes),
    path("admin/notify/scenes/<str:code>/config", views.scene_config),
    path("admin/notify/scenes/<str:code>/receivers", views.scene_receivers),
    path("admin/notify/scenes/<str:code>/template", views.scene_template),
    path("admin/notify/channel", views.channel_config),
    path("admin/notify/channel/test", views.channel_test),
    # 发送队列
    path("admin/notify/queue/summary", views.queue_summary),
    path("admin/notify/queue/messages", views.queue_messages),
    path("admin/notify/queue/push", views.queue_push),
]
