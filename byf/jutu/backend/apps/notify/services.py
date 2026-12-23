"""通知服务层：站内信强制副本 + 钉钉队列 + 配额。

唯一入口 emit()。调用方不决定"要不要站内信"——它永远要。
钉钉凭证未配置时，钉钉侧记 failed（原因写清），站内信不受影响——本地体验正是这样。
"""
from __future__ import annotations

import datetime as dt
import re

from django.conf import settings
from django.utils import timezone

from apps.core.models import SysUser, SysUserRole
from apps.core.services import current_period
from apps.notify.models import (CHANNEL_INBOX, CHANNEL_DINGTALK_APP, NotifyConfig,
                                NotifyReceiver, NotifyScene, NotifyTemplate, SysMessage)

_VAR_RE = re.compile(r"\{\{\s*([a-zA-Z0-9_]+)\s*\}\}")
_QUIET_RE = re.compile(r"^(\d{1,2}):(\d{1,2})-(\d{1,2}):(\d{1,2})$")


def render(text: str, ctx: dict) -> str:
    """{{var}} 替换；未提供的变量保留原样并标注，方便发现模板配错。"""
    def sub(m):
        key = m.group(1)
        return str(ctx[key]) if key in ctx else f"[缺变量:{key}]"
    return _VAR_RE.sub(sub, text or "")


def get_current_template(scene_code: str, channel: str) -> NotifyTemplate | None:
    return (NotifyTemplate.objects
            .filter(scene_code=scene_code, channel=channel, is_current=True)
            .order_by("-version").first())


def _in_quiet_hours() -> bool:
    """22:00-08:00 之间返回 True。只影响钉钉，不影响站内信。"""
    spec = getattr(settings, "NOTIFY_QUIET_HOURS", "")
    m = _QUIET_RE.match(spec or "")
    if not m:
        return False
    h1, m1, h2, m2 = map(int, m.groups())
    now = timezone.localtime().time()
    start = dt.time(h1, m1)
    end = dt.time(h2, m2)
    return (start <= now) if start <= end else (now >= start or now < end)


def scene_enabled(scene_code: str) -> NotifyConfig | None:
    cfg = NotifyConfig.objects.filter(scene_code=scene_code).first()
    if not cfg or not cfg.enabled:
        return None
    scene = NotifyScene.objects.filter(code=scene_code).first()
    if scene and not scene.enabled:
        return None
    return cfg


def resolve_receivers(scene_code: str, explicit: list[SysUser] | None = None) -> list[SysUser]:
    """角色 ∪ 指定人员 ∪ 调用方给的关系人，去重、过滤停用。"""
    users: dict[int, SysUser] = {}
    for u in (explicit or []):
        if u and u.status == "active":
            users.setdefault(u.id, u)
    for row in NotifyReceiver.objects.filter(scene_code=scene_code).select_related("role", "user"):
        if row.receiver_type == "user" and row.user:
            if row.user.status == "active":
                users.setdefault(row.user.id, row.user)
        elif row.receiver_type == "role" and row.role:
            for u in (SysUser.objects
                      .filter(pk__in=SysUserRole.objects.filter(role=row.role).values("user_id"),
                              status="active", deleted_at__isnull=True)):
                users.setdefault(u.id, u)
    return list(users.values())


def emit(scene_code: str, *, ctx: dict, receivers: list[SysUser],
         ref_type: str = "", ref_id=None, ref_no: str = "") -> dict:
    """站内信先落（强制副本），钉钉按场景配置入队。

    ctx 是模板变量（如 doc_no / supplier_name）。模板没配时退回 ctx 里的 title/body/content。
    """
    cfg = scene_enabled(scene_code)
    if not cfg or not receivers:
        return {"inbox": 0, "queued": 0}

    # 站内信
    itpl = get_current_template(scene_code, CHANNEL_INBOX)
    title_txt = render(itpl.title_tpl, ctx) if itpl else str(ctx.get("title", ""))[:128]
    body_txt = render(itpl.body_tpl, ctx) if itpl else str(ctx.get("body") or ctx.get("content") or "")

    inbox_rows = [SysMessage(
        receiver_id=u.id, receiver_type=u.user_type, scene_code=scene_code,
        channel=CHANNEL_INBOX, title=title_txt[:128], content=body_txt,
        ref_type=ref_type, ref_id=ref_id, ref_no=ref_no[:64],
        send_status="sent", sent_at=timezone.now(), quota_period=current_period(),
        dedup_key=f"{scene_code}:{ref_type}:{ref_id}:{CHANNEL_INBOX}:{u.id}",
    ) for u in receivers]
    SysMessage.objects.bulk_create(inbox_rows, ignore_conflicts=True)

    # 钉钉队列
    queued = 0
    if CHANNEL_DINGTALK_APP in (cfg.channels or []) and not _in_quiet_hours():
        dtpl = get_current_template(scene_code, CHANNEL_DINGTALK_APP)
        d_title = render(dtpl.title_tpl, ctx) if dtpl else title_txt
        d_body = render(dtpl.body_tpl, ctx) if dtpl else body_txt
        priority = NotifyScene.objects.filter(code=scene_code).values_list("priority", flat=True).first() or 2
        rows = [SysMessage(
            receiver_id=u.id, receiver_type=u.user_type, scene_code=scene_code,
            channel=CHANNEL_DINGTALK_APP, title=d_title[:128], content=d_body,
            ref_type=ref_type, ref_id=ref_id, ref_no=ref_no[:64],
            send_status="queued", priority=priority, quota_period=current_period(),
            dedup_key=f"{scene_code}:{ref_type}:{ref_id}:{CHANNEL_DINGTALK_APP}:{u.id}",
        ) for u in receivers]
        SysMessage.objects.bulk_create(rows, ignore_conflicts=True)
        queued = len(rows)
    return {"inbox": len(inbox_rows), "queued": queued}


def inbox_for(receiver_id: int, *, unread: bool = False, keyword: str = ""):
    qs = SysMessage.objects.filter(receiver_id=receiver_id, channel=CHANNEL_INBOX)
    if unread:
        qs = qs.filter(read_at__isnull=True)
    if keyword:
        qs = qs.filter(title__icontains=keyword) | qs.filter(ref_no__icontains=keyword)
    return qs.order_by("-created_at", "-id")
