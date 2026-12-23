"""核心序列化器。统一把 ORM 对象转成前端要的扁平结构，不暴露密码等字段。"""
from rest_framework import serializers

from apps.core.models import Supplier, SysPermission, SysRole, SysUser


class RoleBriefSerializer(serializers.ModelSerializer):
    class Meta:
        model = SysRole
        fields = ["id", "code", "name", "is_builtin", "scope"]


class UserBriefSerializer(serializers.ModelSerializer):
    class Meta:
        model = SysUser
        fields = ["id", "mobile", "name", "english_name", "user_type"]


def user_detail(user: SysUser) -> dict:
    return {
        "id": user.id,
        "mobile": user.mobile,
        "name": user.name,
        "english_name": user.english_name,
        "user_type": user.user_type,
        "email": user.email,
        "status": user.status,
        "must_change_pwd": user.must_change_pwd,
        "supplier_id": user.supplier_id,
        "supplier_name": user.supplier.name if user.supplier_id else "",
        "dingtalk_bound": bool(user.dingtalk_userid),
        "wechat_bound": bool(user.wechat_openid),
        "roles": [{"id": r.id, "code": r.code, "name": r.name} for r in user.roles.all()],
        "last_login_at": user.last_login_at.isoformat() if user.last_login_at else None,
        "created_at": user.created_at.isoformat() if user.created_at else None,
    }


def supplier_brief(sp: Supplier) -> dict:
    return {"id": sp.id, "code": sp.code, "name": sp.name}


def permission_node(p: SysPermission, active_ids: set[int]) -> dict:
    return {
        "id": p.id,
        "code": p.code,
        "name": p.name,
        "ptype": p.ptype,
        "checked": p.id in active_ids,
        "children": [permission_node(c, active_ids) for c in p.children.all()],
    }


def role_detail(role: SysRole) -> dict:
    return {
        "id": role.id,
        "code": role.code,
        "name": role.name,
        "is_builtin": role.is_builtin,
        "status": role.status,
        "scope": role.scope,
        "remark": role.remark,
        "user_count": role.role_users.count(),
        "perm_count": role.role_perms.count(),
    }
