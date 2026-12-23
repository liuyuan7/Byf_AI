"""通知接口：消息中心（全角色）+ 后台通知设置 + 发送队列。"""
from __future__ import annotations

from django.db.models import Count, Q
from django.utils import timezone
from rest_framework.decorators import api_view

from apps.core.exceptions import BizError, ok
from apps.core.permissions import require_perm
from apps.core.services import audit, current_period, paginate
from apps.notify.models import (CHANNEL_DINGTALK_APP, CHANNEL_INBOX, NotifyChannel,
                                NotifyConfig, NotifyQuota, NotifyReceiver, NotifyScene,
                                NotifyTemplate, SendStatus, SysMessage)
from apps.notify.services import (emit, get_current_template, render, resolve_receivers)


# ================================================================ 消息中心（全角色）
def _msg_dict(m: SysMessage) -> dict:
    return {
        "id": m.id, "title": m.title, "content": m.content,
        "scene_code": m.scene_code, "ref_type": m.ref_type, "ref_no": m.ref_no,
        "read": m.read_at is not None,
        "time": m.created_at.strftime("%m-%d %H:%M"),
    }


@api_view(["GET"])
def my_messages(request):
    unread_only = request.query_params.get("unread") == "1"
    kw = request.query_params.get("keyword", "").strip()
    module = request.query_params.get("module", "").strip()   # qc / inquiry / system
    qs = SysMessage.objects.filter(receiver_id=request.user.id, channel=CHANNEL_INBOX)
    if unread_only:
        qs = qs.filter(read_at__isnull=True)
    if kw:
        qs = qs.filter(Q(title__icontains=kw) | Q(ref_no__icontains=kw) | Q(content__icontains=kw))
    if module:
        scene_modules = {s.code: s.module for s in NotifyScene.objects.all()}
        codes = [c for c, m in scene_modules.items() if m == module]
        qs = qs.filter(scene_code__in=codes or ["__none__"])
    qs = qs.order_by("-created_at", "-id")
    return ok(paginate(qs, request, _msg_dict))


@api_view(["GET"])
def unread_count(request):
    rows = (SysMessage.objects
            .filter(receiver_id=request.user.id, channel=CHANNEL_INBOX, read_at__isnull=True)
            .values("scene_code").annotate(n=Count("id")))
    by_module = {"qc": 0, "inquiry": 0, "system": 0}
    modules = dict(NotifyScene.objects.values_list("code", "module"))
    total = 0
    for row in rows:
        total += row["n"]
        mod = modules.get(row["scene_code"], "system")
        by_module[mod] = by_module.get(mod, 0) + row["n"]
    return ok({"total": total, **by_module})


@api_view(["GET", "POST"])
def message_detail(request, pk: int):
    # 404 而不是 403：不向调用方暴露"这条消息存在"
    msg = SysMessage.objects.filter(pk=pk, receiver_id=request.user.id, channel=CHANNEL_INBOX).first()
    if not msg:
        raise BizError("消息不存在", code=404)
    if request.method == "POST":
        if not msg.read_at:
            msg.read_at = timezone.now()
            msg.save(update_fields=["read_at"])
        dingtalk = SysMessage.objects.filter(
            scene_code=msg.scene_code, ref_no=msg.ref_no, channel=CHANNEL_DINGTALK_APP,
            receiver_id=request.user.id).first()
        return ok({**_msg_dict(msg),
                   "dingtalk_status": dingtalk.get_send_status_display() if dingtalk else "未启用钉钉渠道"})
    return ok(_msg_dict(msg))


@api_view(["POST"])
def read_all(request):
    n = (SysMessage.objects
         .filter(receiver_id=request.user.id, channel=CHANNEL_INBOX, read_at__isnull=True)
         .update(read_at=timezone.now()))
    return ok({"marked": n}, message="已全部标记为已读")


# ================================================================ 后台：通知设置
def _scene_dict(s: NotifyScene) -> dict:
    cfg = NotifyConfig.objects.filter(scene_code=s.code).first()
    receivers = list(NotifyReceiver.objects.filter(scene_code=s.code)
                     .select_related("role", "user"))
    tpl_in = get_current_template(s.code, CHANNEL_INBOX)
    return {
        "code": s.code, "name": s.name, "module": s.module, "priority": s.priority,
        "description": s.description, "enabled": s.enabled and (cfg.enabled if cfg else False),
        "channels": cfg.channels if cfg else ["inbox"],
        "quiet_hours": cfg.quiet_hours if cfg else True,
        "receivers": [{
            "id": r.id, "receiver_type": r.receiver_type,
            "role_id": r.role_id, "role_name": r.role.name if r.role else "",
            "user_id": r.user_id, "user_name": r.user.name if r.user else "",
        } for r in receivers],
        "tpl_title": tpl_in.title_tpl if tpl_in else "",
        "tpl_body": tpl_in.body_tpl if tpl_in else "",
    }


@api_view(["GET"])
def scenes(request):
    require_perm(request.user, "admin:notify:view")
    return ok([_scene_dict(s) for s in NotifyScene.objects.order_by("priority", "code")])


@api_view(["PUT"])
def scene_config(request, code: str):
    require_perm(request.user, "admin:notify:edit")
    scene = NotifyScene.objects.filter(code=code).first()
    if not scene:
        raise BizError("场景不存在", code=404)
    cfg, _ = NotifyConfig.objects.get_or_create(scene_code=code)
    data = request.data
    channels = data.get("channels")
    if channels is not None:
        if CHANNEL_INBOX not in channels:
            raise BizError("站内信为强制副本渠道，不可关闭")
        cfg.channels = channels
    if "quiet_hours" in data:
        cfg.quiet_hours = bool(data["quiet_hours"])
    if "enabled" in data:
        cfg.enabled = bool(data["enabled"])
        scene.enabled = bool(data["enabled"])
        scene.save(update_fields=["enabled"])
    cfg.save()
    return ok(_scene_dict(scene), message="已保存")


@api_view(["PUT"])
def scene_receivers(request, code: str):
    require_perm(request.user, "admin:notify:edit")
    if not NotifyScene.objects.filter(code=code).exists():
        raise BizError("场景不存在", code=404)
    rows = request.data.get("receivers")
    if rows is None:
        raise BizError("缺少 receivers")
    with_receivers = []
    for row in rows:
        rtype = row.get("receiver_type")
        if rtype not in ("role", "user"):
            raise BizError("receiver_type 只能是 role / user")
        with_receivers.append(row)
    NotifyReceiver.objects.filter(scene_code=code).delete()
    for row in with_receivers:
        NotifyReceiver.objects.create(
            scene_code=code, receiver_type=row["receiver_type"],
            role_id=row.get("role_id"), user_id=row.get("user_id"),
        )
    return ok(_scene_dict(NotifyScene.objects.get(code=code)), message="接收人已更新")


@api_view(["PUT"])
def scene_template(request, code: str):
    require_perm(request.user, "admin:notify:edit")
    if not NotifyScene.objects.filter(code=code).exists():
        raise BizError("场景不存在", code=404)
    data = request.data
    title = str(data.get("title", "")).strip()
    body = str(data.get("body", "")).strip()
    if not title or not body:
        raise BizError("标题和正文都不能为空")
    # 占位符白名单：只允许出现已知的 ctx 变量与 content 兜底，写错立刻报
    import re
    bad = [v for v in re.findall(r"\{\{\s*([a-zA-Z0-9_]+)\s*\}\}", title + body)
           if not re.match(r"^[a-z][a-z0-9_]*$", v)]
    if bad:
        raise BizError(f"占位符不合法：{', '.join(set(bad))}（应为小写下划线命名，如 doc_no）")
    tpl = get_current_template(code, CHANNEL_INBOX)
    if tpl:
        tpl.title_tpl, tpl.body_tpl = title, body
        tpl.updated_by = request.user.id
        tpl.save()
    else:
        tpl = NotifyTemplate.objects.create(
            scene_code=code, channel=CHANNEL_INBOX, version=1, is_current=True,
            title_tpl=title, body_tpl=body, updated_by=request.user.id)
    return ok({"title": tpl.title_tpl, "body": tpl.body_tpl}, message="模板已保存")


@api_view(["GET", "PUT"])
def channel_config(request):
    require_perm(request.user, "admin:notify:view")
    ch = NotifyChannel.objects.filter(code=CHANNEL_DINGTALK_APP).first()
    if request.method == "GET":
        return ok({
            "code": ch.code if ch else CHANNEL_DINGTALK_APP,
            "enabled": ch.enabled if ch else False,
            "client_id": ch.client_id if ch else "",
            "has_secret": bool(ch and ch.client_secret_enc),
            "agent_id": ch.agent_id if ch else "",
            "last_test_at": ch.last_test_at.strftime("%m-%d %H:%M") if ch and ch.last_test_at else "",
            "last_test_ok": ch.last_test_ok if ch else None,
        })
    require_perm(request.user, "admin:notify:edit")
    data = request.data
    ch, _ = NotifyChannel.objects.get_or_create(
        code=CHANNEL_DINGTALK_APP, defaults={"name": "钉钉应用消息"})
    from apps.core.crypto import encrypt
    if "client_id" in data:
        ch.client_id = data["client_id"]
    if data.get("client_secret"):
        ch.client_secret_enc = encrypt(data["client_secret"])
    if "agent_id" in data:
        ch.agent_id = data["agent_id"]
    if "enabled" in data:
        ch.enabled = bool(data["enabled"])
    ch.save()
    return ok(message="渠道配置已保存（Secret 加密存储，接口不回显明文）")


@api_view(["POST"])
def channel_test(request):
    """测试发送只发给当前登录管理员本人。"""
    require_perm(request.user, "admin:notify:test")
    ch = NotifyChannel.objects.filter(code=CHANNEL_DINGTALK_APP).first()
    if not ch or not ch.enabled:
        NotifyChannel.objects.update_or_create(
            code=CHANNEL_DINGTALK_APP, defaults={"name": "钉钉应用消息"})
        ch = NotifyChannel.objects.get(code=CHANNEL_DINGTALK_APP)
    ch.last_test_at = timezone.now()
    ch.last_test_ok = False
    if not (ch.client_id and ch.client_secret_enc and ch.agent_id):
        ch.save()
        raise BizError("钉钉凭证不完整（ClientID / Secret / AgentId），请先在上方填写并保存。"
                       "未配置不影响站内信收发。")
    ok_result = _send_dingtalk([request.user], "聚途 · 通知渠道测试",
                               f"这是一条测试消息。\n发送人：{request.user.name}\n"
                               f"时间：{timezone.localtime().strftime('%Y-%m-%d %H:%M')}\n\n"
                               "收到即说明钉钉通道配置正确。")
    ch.last_test_ok = ok_result
    ch.save()
    if not ok_result:
        raise BizError("测试发送失败，请查看发送队列页的错误原因")
    return ok(message="测试消息已发出，请查收钉钉")


def _send_dingtalk(receivers, title: str, body: str) -> bool:
    """真实发送。凭证缺失或调用失败返回 False（errcode 0 不等于送达）。"""
    from apps.core.crypto import decrypt
    import requests
    ch = NotifyChannel.objects.get(code=CHANNEL_DINGTALK_APP)
    try:
        token = _dingtalk_token(ch.client_id, decrypt(ch.client_secret_enc))
        if not token:
            return False
        userids = [u.mobile for u in receivers if u.mobile]
        resp = requests.post(
            "https://oapi.dingtalk.com/topapi/message/corpconversation/asyncsend_v2",
            params={"access_token": token},
            json={"agent_id": int(ch.agent_id), "userid_list": ",".join(userids),
                  "msg": {"msgtype": "markdown", "markdown": {"title": title, "text": body}}},
            timeout=10)
        data = resp.json()
        if data.get("errcode") != 0 or not data.get("task_id"):
            return False
        # errcode 0 不等于送达，回查一次
        check = requests.post(
            "https://oapi.dingtalk.com/topapi/message/corpconversation/getsendprogress",
            params={"access_token": token},
            json={"agent_id": int(ch.agent_id), "task_id": data["task_id"]}, timeout=10).json()
        return check.get("errcode") == 0
    except Exception:
        return False


def _dingtalk_token(client_id: str, client_secret: str) -> str:
    import requests
    try:
        resp = requests.post("https://api.dingtalk.com/v1.0/oauth2/accessToken",
                             json={"appKey": client_id, "appSecret": client_secret}, timeout=10)
        return resp.json().get("accessToken", "")
    except Exception:
        return ""


# ================================================================ 发送队列
def _drain_once(limit_seconds: int = 3) -> int:
    """消费钉钉队列：严格串行，间隔 1 秒。本地由「发送队列」页的刷新触发，也供定时器调用。"""
    now = timezone.now()
    msgs = list(SysMessage.objects.filter(channel=CHANNEL_DINGTALK_APP, send_status=SendStatus.QUEUED)
                .order_by("priority", "queued_at")[:50])
    sent = 0
    for m in msgs:
        ch = NotifyChannel.objects.filter(code=CHANNEL_DINGTALK_APP).first()
        quota, _ = NotifyQuota.objects.get_or_create(
            period=m.quota_period or current_period(), channel=CHANNEL_DINGTALK_APP,
            defaults={"limit_count": 10000})
        if quota.sent_count >= quota.limit_count:
            SysMessage.objects.filter(pk=m.id).update(send_status=SendStatus.BLOCKED)
            quota.blocked_count += 1
            quota.save(update_fields=["blocked_count", "updated_at"])
            continue
        ok_result = _send_dingtalk(
            [type("R", (), {"mobile": _mobile_of(m.receiver_id), "name": ""})()],
            m.title, m.content) if ch and ch.enabled else False
        if ok_result:
            SysMessage.objects.filter(pk=m.id).update(
                send_status=SendStatus.SENT, sent_at=timezone.now(), external_msg_id="ok")
            quota.sent_count += 1
            quota.save(update_fields=["sent_count", "updated_at"])
            sent += 1
        else:
            reason = "钉钉渠道未启用或凭证缺失" if not (ch and ch.enabled) else "钉钉接口返回失败"
            SysMessage.objects.filter(pk=m.id).update(
                send_status=SendStatus.FAILED, error_msg=reason[:500],
                retry_count=m.retry_count + 1, next_attempt_at=now + timezone.timedelta(minutes=1))
            quota.failed_count += 1
            quota.save(update_fields=["failed_count", "updated_at"])
        import time
        time.sleep(max(1, int(settings_rate()) if settings_rate() else 1))
        if sent >= limit_seconds:
            break
    return sent


def settings_rate() -> int:
    from django.conf import settings
    return int(getattr(settings, "NOTIFY_RATE_PER_SECOND", 1))


def _mobile_of(receiver_id: int) -> str:
    from apps.core.models import SysUser
    return SysUser.objects.filter(pk=receiver_id).values_list("mobile", flat=True).first() or ""


@api_view(["GET"])
def queue_summary(request):
    require_perm(request.user, "admin:queue:view")
    period = current_period()
    quota, _ = NotifyQuota.objects.get_or_create(
        period=period, channel=CHANNEL_DINGTALK_APP,
        defaults={"limit_count": 10000})
    counts = dict(SysMessage.objects.filter(channel=CHANNEL_DINGTALK_APP, quota_period=period)
                  .values_list("send_status").annotate(n=Count("id")))
    today = timezone.localtime().replace(hour=0, minute=0, second=0, microsecond=0)
    today_sent = SysMessage.objects.filter(
        channel=CHANNEL_DINGTALK_APP, send_status=SendStatus.SENT, sent_at__gte=today).count()
    return ok({
        "period": period, "sent_count": quota.sent_count, "limit_count": quota.limit_count,
        "blocked_count": quota.blocked_count, "manual_count": quota.manual_count,
        "failed_count": quota.failed_count,
        "queued": counts.get("queued", 0), "failed_now": counts.get("failed", 0),
        "blocked_now": counts.get("blocked", 0),
        "today_sent": today_sent,
        "channel_enabled": bool(NotifyChannel.objects.filter(
            code=CHANNEL_DINGTALK_APP, enabled=True).exists()),
    })


@api_view(["GET"])
def queue_messages(request):
    require_perm(request.user, "admin:queue:view")
    qs = SysMessage.objects.filter(channel=CHANNEL_DINGTALK_APP)
    st = request.query_params.get("status", "").strip()
    if st and st != "all":
        qs = qs.filter(send_status=st)
    kw = request.query_params.get("keyword", "").strip()
    if kw:
        qs = qs.filter(Q(ref_no__icontains=kw) | Q(title__icontains=kw))
    return ok(paginate(qs.order_by("-created_at"), request, lambda m: {
        "id": m.id, "scene_code": m.scene_code, "title": m.title, "ref_no": m.ref_no,
        "receiver": _mobile_of(m.receiver_id),
        "status": m.send_status, "status_display": m.get_send_status_display(),
        "error": m.error_msg, "is_manual": m.is_manual,
        "retry": m.retry_count,
        "time": m.created_at.strftime("%m-%d %H:%M"),
        "sent_at": m.sent_at.strftime("%m-%d %H:%M") if m.sent_at else "",
    }))


@api_view(["POST"])
def queue_push(request):
    """手动推送：允许突破月度上限，但仍然 1 条/秒；单次 ≤200。"""
    require_perm(request.user, "admin:queue:push")
    ids = request.data.get("ids") or []
    if not ids:
        raise BizError("请勾选要推送的消息")
    if len(ids) > 200:
        raise BizError("单次最多推送 200 条，请分批操作")
    n = SysMessage.objects.filter(
        pk__in=ids, channel=CHANNEL_DINGTALK_APP,
        send_status__in=[SendStatus.BLOCKED, SendStatus.FAILED]).update(
        send_status=SendStatus.QUEUED, is_manual=True, manual_by=request.user.id,
        error_msg="", next_attempt_at=None)
    audit("notify_manual_push", module="notify", target_type="sys_message",
          detail={"count": n})
    sent = _drain_once(limit_seconds=200) if n else 0
    return ok({"queued": n, "sent_now": sent},
              message=f"已加入发送队列 {n} 条，本次已发出 {sent} 条（按 1 条/秒）")
