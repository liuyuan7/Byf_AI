"""
登录认证（无短信验证码）。

安全策略（需求 V0.8 / 技术 V1.8）：
1. 对外统一提示「账号或密码错误」——冻结/停用/待分配/锁定/无后台权限都不区分，
   否则等于免费送一个账号探测接口；
2. 失败 5 次锁 30 分钟，锁定期内不再累加（避免被反复试错彻底锁死）；
3. 管理入口只多校验一个 admin:entry 权限码，不是第二套密码。
"""
import datetime as dt

from django.conf import settings
from django.core.cache import cache
from django.db.models import    F
from django.utils import timezone
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.permissions import AllowAny

from apps.core.auth import decode_token, issue_tokens
from apps.core.exceptions import BizError, ok
from apps.core.models import SysUser, UserStatus
from apps.core.serializers import user_detail
from apps.core.services import audit
from apps.core.services import get_user_permissions

GENERIC_ERROR = "账号或密码错误"


def _check_ip_limit(ip: str):
    """单 IP 每分钟限流。用 cache 实现，Redis 下多实例共享；单实例 locmem 也够。"""
    key = f"login:ip:{ip}"
    if cache.add(key, 1, 60):
        return
    try:
        hits = cache.incr(key)
    except ValueError:
        cache.set(key, 1, 60)
        return
    if hits > settings.LOGIN_IP_LIMIT_PER_MIN:
        raise BizError("尝试过于频繁，请稍后再试", code=429)


def _body(request, key, default=""):
    data = request.data if isinstance(request.data, dict) else {}
    return str(data.get(key, default) or default).strip()


@api_view(["POST"])
@authentication_classes([])   # 登录接口不解析旧 token：过期的 token 不该挡住重新登录
@permission_classes([AllowAny])
def login(request):
    """普通用户入口。"""
    return _do_login(request, admin_entry=False)


@api_view(["POST"])
@authentication_classes([])
@permission_classes([AllowAny])
def admin_login(request):
    """管理入口。仅多一道 admin:entry 权限码校验，密码仍是同一个。"""
    return _do_login(request, admin_entry=True)


def _do_login(request, admin_entry: bool):
    mobile = _body(request, "mobile") or _body(request, "account")
    password = _body(request, "password")
    if not mobile or not password:
        raise BizError("请输入账号和密码")

    from apps.core.middleware import current_ip

    ip = current_ip() or "unknown"
    _check_ip_limit(ip)

    user = SysUser.objects.filter(mobile=mobile, deleted_at__isnull=True).first()
    if not user or not user.check_password(password):
        if user:
            _bump_fail(user)
        audit("login", module="auth", account=mobile, result="fail", detail={"reason": "bad_credential"},
              is_admin_entry=admin_entry)
        raise BizError(GENERIC_ERROR, code=401, http_status=401)

    if user.locked_until and user.locked_until > timezone.now():
        audit("login", module="auth", account=mobile, result="fail", detail={"reason": "locked"},
              is_admin_entry=admin_entry)
        raise BizError(GENERIC_ERROR, code=401, http_status=401)

    if user.status != UserStatus.ACTIVE:
        audit("login", module="auth", account=mobile, result="fail",
              detail={"reason": f"status:{user.status}"}, is_admin_entry=admin_entry)
        raise BizError(GENERIC_ERROR, code=401, http_status=401)

    if admin_entry and not user.has_perm_code("admin:entry"):
        audit("login", module="auth", account=mobile, result="fail", detail={"reason": "no_admin_entry"},
              is_admin_entry=True)
        raise BizError(GENERIC_ERROR, code=401, http_status=401)

    if not user.roles.exists():
        audit("login", module="auth", account=mobile, result="fail", detail={"reason": "no_role"},
              is_admin_entry=admin_entry)
        raise BizError("账号尚未分配角色，请联系管理员", code=403)

    # 登录成功：清失败计数
    user.fail_count = 0
    user.locked_until = None
    user.last_login_at = timezone.now()
    user.last_login_ip = ip
    user.save(update_fields=["fail_count", "locked_until", "last_login_at", "last_login_ip"])

    tokens = issue_tokens(user)
    perms = get_user_permissions(user)
    audit("login", module="auth", account=mobile, result="success", is_admin_entry=admin_entry)

    return ok({
        **tokens,
        "user": user_detail(user),
        "permissions": perms,
        "menus": _build_menus(perms),
        "admin_entry": admin_entry,
    })


def _bump_fail(user: SysUser):
    now = timezone.now()
    if user.locked_until and user.locked_until > now:
        return  # 锁定期内不再累加
    limit = settings.LOGIN_FAIL_LIMIT
    user.fail_count = F("fail_count") + 1
    user.save(update_fields=["fail_count"])
    user.refresh_from_db(fields=["fail_count"])
    if user.fail_count >= limit:
        user.locked_until = now + dt.timedelta(minutes=settings.LOGIN_LOCK_MINUTES)
        user.fail_count = 0
        user.save(update_fields=["locked_until", "fail_count"])


def _build_menus(perms: list[str]) -> list[dict]:
    """只返回有权限的模块，前端不显示无权限菜单，后端接口仍然独立校验。"""
    modules = [p for p in perms if ":" not in p]
    return [{"code": m} for m in modules]


@api_view(["POST"])
@authentication_classes([])
@permission_classes([AllowAny])
def refresh(request):
    token = _body(request, "refresh_token")
    if not token:
        raise BizError("缺少 refresh_token")
    payload = decode_token(token, "refresh")
    user = SysUser.objects.filter(pk=payload["sub"], deleted_at__isnull=True).first()
    if not user or user.status != UserStatus.ACTIVE or payload.get("ver") != user.token_version:
        raise BizError("登录已失效，请重新登录", code=401, http_status=401)
    return ok(issue_tokens(user))


@api_view(["GET"])
def me(request):
    user = request.user
    return ok({
        "user": user_detail(user),
        "permissions": get_user_permissions(user),
    })


@api_view(["POST"])
def logout(request):
    """无状态 JWT，退出即让当前 token 立即失效：token_version + 1。"""
    user = request.user
    user.token_version += 1
    user.save(update_fields=["token_version"])
    audit("logout", module="auth")
    return ok(message="已退出登录")


@api_view(["POST"])
def change_password(request):
    user = request.user
    old = _body(request, "old_password")
    new = _body(request, "new_password")
    if not user.check_password(old):
        raise BizError("原密码不正确")
    validate_password_strength(new, user.mobile)
    user.set_password(new)
    user.must_change_pwd = False
    user.token_version += 1  # 改密后其他设备立即掉线
    user.save(update_fields=["password", "must_change_pwd", "token_version"])
    audit("change_password", module="auth")
    return ok(issue_tokens(user), message="密码已修改，其他设备需重新登录")


def validate_password_strength(pwd: str, mobile: str = ""):
    if len(pwd) < settings.PWD_MIN_LENGTH:
        raise BizError(f"密码至少 {settings.PWD_MIN_LENGTH} 位")
    if not any(c.isalpha() for c in pwd) or not any(c.isdigit() for c in pwd):
        raise BizError("密码需同时包含字母和数字")
    if mobile and pwd == mobile:
        raise BizError("密码不能与手机号相同")
