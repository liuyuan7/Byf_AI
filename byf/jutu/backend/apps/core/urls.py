from django.urls import path

from apps.core import views_auth, views_file, views_role, views_supplier, views_user

urlpatterns = [
    # 认证
    path("auth/login", views_auth.login),
    path("auth/admin-login", views_auth.admin_login),
    path("auth/refresh", views_auth.refresh),
    path("auth/logout", views_auth.logout),
    path("me", views_auth.me),
    path("me/password", views_auth.change_password),
    # 用户管理
    path("admin/users", views_user.user_list),
    path("admin/users/create", views_user.user_create),
    path("admin/users/template", views_user.user_import_template),
    path("admin/users/import", views_user.user_import),
    path("admin/users/<int:pk>", views_user.user_detail_view),
    path("admin/users/<int:pk>/status", views_user.user_status),
    path("admin/users/<int:pk>/reset-password", views_user.user_reset_password),
    # 角色与权限
    path("admin/roles", views_role.role_list),
    path("admin/roles/create", views_role.role_create),
    path("admin/roles/<int:pk>", views_role.role_update),
    path("admin/roles/<int:pk>/delete", views_role.role_delete),
    path("admin/roles/<int:pk>/permissions", views_role.role_permissions),
    path("admin/permissions/tree", views_role.permission_tree),
    # 供应商
    path("suppliers", views_supplier.supplier_list),
    path("suppliers/create", views_supplier.supplier_create),
    path("suppliers/<int:pk>", views_supplier.supplier_detail),
    # 审计
    path("admin/audit-logs", views_supplier.audit_list),
    # 文件
    path("files", views_file.upload),
    path("files/by-biz", views_file.list_by_biz),
    path("files/<int:pk>", views_file.download),
    path("files/<int:pk>/delete", views_file.delete),
]
