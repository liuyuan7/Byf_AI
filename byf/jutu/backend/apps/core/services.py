"""核心服务：权限查询（带缓存）、审计落库、系统参数读写、分页。"""
import datetime as dt
from typing import Iterable

from django.core.cache import cache
from django.db import transaction
from django.utils import timezone

from apps.core.middleware import current_ip, current_ua
from apps.core.models import SysAuditLog, SysConfig, SysRolePermission, SysUser

PERM_CACHE_TTL = 300


# ------------------------------------------------------------------ 权限
def _perm_cache_key(user_id: int) -> str:
    return f"perm:user:{user_id}"


def get_user_permissions(user: SysUser) -> list[str]:
    """多角色权限并集。缓存 5 分钟；角色变更时由 invalidate_perm_cache 主动清。"""
    key = _perm_cache_key(user.id)
    cached = cache.get(key)
    if cached is not None:
        return cached
    codes = list(
        SysRolePermission.objects.filter(
            role__role_users__user_id=user.id, role__status="enabled"
        ).values_list("permission__code", flat=True)
    )
    codes = sorted(set(codes))
    cache.set(key, codes, PERM_CACHE_TTL)
    return codes


def invalidate_perm_cache(user_ids: Iterable[int] | None = None):
    if user_ids is None:
        cache.delete_pattern("perm:user:*") if hasattr(cache, "delete_pattern") else None
        return
    for uid in user_ids:
        cache.delete(_perm_cache_key(uid))


def invalidate_role_cache(role_id: int):
    """角色权限变了，所有持有该角色的人缓存都要清。"""
    from apps.core.models import SysUserRole

    uids = list(SysUserRole.objects.filter(role_id=role_id).values_list("user_id", flat=True))
    invalidate_perm_cache(uids)


# ------------------------------------------------------------------ 审计
def audit(action: str, *, module: str = "", target_type: str = "", target_id=None,
          detail=None, user=None, account: str = "", result: str = "success",
          is_admin_entry: bool = False):
    """写审计日志。永不抛异常——审计不能反过来打断业务。"""
    try:
        if user is None:
            from apps.core.middleware import get_current_request

            req = get_current_request()
            user = getattr(req, "user", None) if req else None
        SysAuditLog.objects.create(
            user_id=getattr(user, "id", None),
            account=account or getattr(user, "mobile", "") or "",
            module=module,
            action=action,
            target_type=target_type,
            target_id=target_id,
            detail=detail,
            ip=current_ip(),
            ua=current_ua(),
            result=result,
            is_admin_entry=is_admin_entry,
        )
    except Exception:  # noqa: BLE001
        import logging

        logging.getLogger("jutu").exception("审计日志写入失败: %s", action)


# ------------------------------------------------------------------ 系统参数
def get_config(key: str, default=None):
    cached = cache.get(f"cfg:{key}")
    if cached is not None:
        return cached
    row = SysConfig.objects.filter(key=key).first()
    if not row:
        return default
    value = row.value
    if row.is_encrypted and value:
        from apps.core.crypto import decrypt

        try:
            value = decrypt(value)
        except Exception:  # noqa: BLE001
            value = ""
    if row.value_type == "int":
        try:
            value = int(value)
        except (TypeError, ValueError):
            value = default
    elif row.value_type == "bool":
        value = str(value).lower() in ("1", "true", "yes", "on")
    cache.set(f"cfg:{key}", value, 60)
    return value


def set_config(key: str, value, *, encrypted: bool = False, grp: str = "general",
               value_type: str = "string", remark: str = ""):
    stored = "" if value is None else str(value)
    if encrypted and stored:
        from apps.core.crypto import encrypt

        stored = encrypt(stored)
    SysConfig.objects.update_or_create(
        key=key,
        defaults={"value": stored, "is_encrypted": encrypted, "grp": grp,
                  "value_type": value_type, "remark": remark},
    )
    cache.delete(f"cfg:{key}")


# ------------------------------------------------------------------ 时间与分页
def current_period(when=None) -> str:
    """配额周期：自然月，按 Asia/Shanghai。"""
    d = when or timezone.localtime()
    return d.strftime("%Y-%m")


def paginate(queryset, request, serializer_fn, page_size: int = 20):
    try:
        page = max(int(request.query_params.get("page", 1)), 1)
    except (TypeError, ValueError):
        page = 1
    try:
        size = min(max(int(request.query_params.get("page_size", page_size)), 1), 200)
    except (TypeError, ValueError):
        size = page_size
    total = queryset.count()
    start = (page - 1) * size
    rows = queryset[start:start + size]
    return {
        "items": [serializer_fn(x) for x in rows],
        "total": total,
        "page": page,
        "page_size": size,
        "pages": (total + size - 1) // size,
    }


def parse_dt(text: str | None):
    if not text:
        return None
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
        try:
            return timezone.make_aware(dt.datetime.strptime(text, fmt))
        except ValueError:
            continue
    return None
