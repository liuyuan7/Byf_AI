"""角色与权限管理。

关键规则：
- 内置 7 个角色不可删除，但可调权限；
- 删除自定义角色时，同一事务内解除关联；因此一个角色都不剩的用户置 pending_role 并禁止登录；
- 权限变更后必须失效权限缓存，否则在线用户要等 5 分钟才生效。
"""
from django.db import transaction
from django.db.models import F
from rest_framework.decorators import api_view

from apps.core.exceptions import BizError, ok
from apps.core.models import SysPermission, SysRole, SysRolePermission, SysUser, SysUserRole, UserStatus
from apps.core.permissions import require_perm
from apps.core.serializers import permission_node, role_detail
from apps.core.services import audit, invalidate_perm_cache, invalidate_role_cache


@api_view(["GET"])
def role_list(request):
    require_perm(request.user, "admin:role:view")
    roles = SysRole.objects.all().order_by("-is_builtin", "id")
    return ok([role_detail(r) for r in roles])


@api_view(["POST"])
def role_create(request):
    require_perm(request.user, "admin:role:create")
    code = str(request.data.get("code", "")).strip()
    name = str(request.data.get("name", "")).strip()
    if not code or not name:
        raise BizError("角色编码和名称必填")
    if not code.isascii() or not code.replace("_", "").isalnum():
        raise BizError("角色编码只能用英文字母、数字和下划线")
    if SysRole.objects.filter(code=code).exists():
        raise BizError(f"角色编码 {code} 已存在")
    role = SysRole.objects.create(
        code=code, name=name, is_builtin=False,
        scope=str(request.data.get("scope", "all")),
        remark=str(request.data.get("remark", "")).strip(),
    )
    audit("role_create", module="admin", target_type="sys_role", target_id=role.id,
          detail={"code": code, "name": name})
    return ok(role_detail(role), message="角色已创建")


@api_view(["PUT"])
def role_update(request, pk: int):
    require_perm(request.user, "admin:role:edit")
    role = SysRole.objects.filter(pk=pk).first()
    if not role:
        raise BizError("角色不存在", code=404)
    if "name" in request.data and not role.is_builtin:
        role.name = str(request.data["name"]).strip()
    elif "name" in request.data and role.is_builtin:
        raise BizError("内置角色的名称不可修改，但可以调整权限")
    if "remark" in request.data:
        role.remark = str(request.data["remark"]).strip()
    if "scope" in request.data and not role.is_builtin:
        role.scope = str(request.data["scope"])
    role.save()
    audit("role_update", module="admin", target_type="sys_role", target_id=role.id)
    return ok(role_detail(role), message="已保存")


@api_view(["POST", "DELETE"])
def role_delete(request, pk: int):
    require_perm(request.user, "admin:role:delete")
    role = SysRole.objects.filter(pk=pk).first()
    if not role:
        raise BizError("角色不存在", code=404)
    if role.is_builtin:
        raise BizError("内置角色不可删除；如需收回权限，请调整该角色的权限项")

    with transaction.atomic():
        affected = list(SysUserRole.objects.filter(role=role).values_list("user_id", flat=True))
        SysUserRole.objects.filter(role=role).delete()
        SysRolePermission.objects.filter(role=role).delete()
        role.delete()
        # 受影响用户若一个角色都不剩，置为待分配并踢下线
        for uid in affected:
            if not SysUserRole.objects.filter(user_id=uid).exists():
                SysUser.objects.filter(pk=uid).update(
                    status=UserStatus.PENDING_ROLE, token_version=F("token_version") + 1
                )
        invalidate_perm_cache(affected)

    audit("role_delete", module="admin", target_type="sys_role", target_id=pk,
          detail={"affected_users": len(affected)})
    return ok({"affected_users": len(affected)},
              message=f"角色已删除，影响 {len(affected)} 人；无其他角色的账号已置为待分配")


@api_view(["GET"])
def permission_tree(request):
    require_perm(request.user, "admin:role:view")
    role_id = request.query_params.get("role_id")
    active_ids = set()
    if role_id:
        active_ids = set(SysRolePermission.objects.filter(role_id=role_id)
                         .values_list("permission_id", flat=True))
    roots = SysPermission.objects.filter(parent__isnull=True).prefetch_related("children__children")
    return ok([permission_node(p, active_ids) for p in roots])


@api_view(["PUT"])
def role_permissions(request, pk: int):
    require_perm(request.user, "admin:role:edit")
    role = SysRole.objects.filter(pk=pk).first()
    if not role:
        raise BizError("角色不存在", code=404)
    perm_ids = request.data.get("permission_ids") or []
    if not isinstance(perm_ids, list):
        raise BizError("permission_ids 必须是数组")
    perms = list(SysPermission.objects.filter(id__in=perm_ids))
    if len(perms) != len(set(perm_ids)):
        raise BizError("包含不存在的权限项")

    with transaction.atomic():
        SysRolePermission.objects.filter(role=role).delete()
        SysRolePermission.objects.bulk_create(
            [SysRolePermission(role=role, permission=p) for p in perms], ignore_conflicts=True
        )
    invalidate_role_cache(role.id)
    audit("role_permissions", module="admin", target_type="sys_role", target_id=role.id,
          detail={"count": len(perms)})
    return ok({"count": len(perms)}, message="权限已保存，相关用户下次请求即生效")
