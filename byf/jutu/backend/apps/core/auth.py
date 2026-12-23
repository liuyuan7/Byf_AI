"""JWT 认证：Access 2h + Refresh 7d，token_version 可变（停用/改密即失效）。"""
import datetime as dt
import jwt
from django.conf import settings
from rest_framework import authentication, exceptions

from apps.core.models import SysUser, UserStatus

ALGO = "HS256"


def _now():
    return dt.datetime.now(dt.timezone.utc)


def issue_tokens(user: SysUser) -> dict:
    now = _now()
    access_exp = now + dt.timedelta(minutes=settings.JWT_ACCESS_MINUTES)
    refresh_exp = now + dt.timedelta(days=settings.JWT_REFRESH_DAYS)
    base = {"sub": str(user.id), "ver": user.token_version}
    access = jwt.encode({**base, "typ": "access", "exp": access_exp, "iat": now}, settings.JWT_SECRET, algorithm=ALGO)
    refresh = jwt.encode({**base, "typ": "refresh", "exp": refresh_exp, "iat": now}, settings.JWT_SECRET, algorithm=ALGO)
    return {
        "access_token": access,
        "refresh_token": refresh,
        "expires_in": settings.JWT_ACCESS_MINUTES * 60,
    }


def decode_token(token: str, expect_type: str = "access") -> dict:
    try:
        payload = jwt.decode(token, settings.JWT_SECRET, algorithms=[ALGO])
    except jwt.ExpiredSignatureError:
        raise exceptions.AuthenticationFailed("登录已过期")
    except jwt.InvalidTokenError:
        raise exceptions.AuthenticationFailed("登录凭证无效")
    if payload.get("typ") != expect_type:
        raise exceptions.AuthenticationFailed("登录凭证类型错误")
    return payload


class JWTAuthentication(authentication.BaseAuthentication):
    keyword = "Bearer"

    def authenticate_header(self, request):
        # 必须返回 WWW-Authenticate，否则 DRF 会把 401 退化成 403，
        # 前端就分不清"未登录"和"没权限"。
        return self.keyword

    def authenticate(self, request):
        header = authentication.get_authorization_header(request).decode("utf-8", "ignore")
        if not header:
            return None
        parts = header.split()
        if len(parts) != 2 or parts[0] != self.keyword:
            raise exceptions.AuthenticationFailed("认证头格式错误")
        payload = decode_token(parts[1], "access")
        try:
            user = SysUser.objects.get(pk=int(payload["sub"]), deleted_at__isnull=True)
        except (SysUser.DoesNotExist, KeyError, ValueError):
            raise exceptions.AuthenticationFailed("用户不存在")
        if payload.get("ver") != user.token_version:
            raise exceptions.AuthenticationFailed("登录已失效，请重新登录")
        if user.status != UserStatus.ACTIVE:
            raise exceptions.AuthenticationFailed("账号不可用")
        return (user, payload)
