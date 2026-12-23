"""权限校验：接口层只认权限码，不认角色名。

为什么不认角色：角色可自定义、可增删，写死角色名会让"新建一个角色"变成改代码。
权限码是稳定契约，角色只是权限码的集合。
"""
from rest_framework import permissions

from apps.core.exceptions import BizError


class IsAuthenticatedStrict(permissions.BasePermission):
    def has_permission(self, request, view):
        if not getattr(request, "user", None):
            raise BizError("请先登录", code=401, http_status=401)
        return True


class HasPerm(permissions.BasePermission):
    """在 ViewSet 上声明 required_perm / required_perm_map。

    required_perm_map 形如 {'list': 'qc:doc', 'claim': 'qc:doc:claim'}，
    没在 map 里声明的 action 回落到 required_perm。
    """

    message = "没有该操作权限"

    def has_permission(self, request, view):
        user = getattr(request, "user", None)
        if not user:
            raise BizError("请先登录", code=401, http_status=401)

        perm_map = getattr(view, "required_perm_map", None) or {}
        action = getattr(view, "action", None)
        code = perm_map.get(action) or getattr(view, "required_perm", None)

        if not code:
            # 没声明权限码的接口默认放行（登录即可），避免漏配导致整块不可用
            return True
        if not user.has_perm_code(code):
            raise BizError(f"没有权限：{code}", code=403)
        return True


def require_perm(user, code: str):
    if not user.has_perm_code(code):
        raise BizError(f"没有权限：{code}", code=403)
