"""询价业务接口。

可见性是服务端强制的：
- 销售端响应里根本没有 cost 字段，也没有成本附件；
- inq_cost 附件的下载/列表在文件接口层也按权限闸死。
"""
from __future__ import annotations

from decimal import Decimal, InvalidOperation

from django.conf import settings
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from rest_framework.decorators import api_view

from apps.core.exceptions import BizError, ok
from apps.core.permissions import require_perm
from apps.core.services import audit, paginate
from apps.inquiry.models import (Inquiry, InquiryCostVersion, InquiryQuoteVersion,
                                 InquiryStatus, VersionStatus)
from apps.notify.services import emit


def _is_supplier(user) -> bool:
    return user.user_type == "supplier"


def _can_see_cost(user, inq: Inquiry) -> bool:
    if _is_supplier(user):
        return False
    return user.has_perm_code("inq:cost:view")


def _inq_dict(i: Inquiry, user, brief: bool = False) -> dict:
    data = {
        "id": i.id, "inquiry_no": i.inquiry_no, "inquiry_name": i.inquiry_name,
        "sales_id": i.sales_id, "sales_name": i.sales.name,
        "remark": i.remark, "status": i.status,
        "submitted_at": i.submitted_at.strftime("%m-%d %H:%M") if i.submitted_at else "",
        "claimed_by": i.claimed_by_id,
        "claimed_by_name": i.claimed_by.name if i.claimed_by else "",
        "claimed_at": i.claimed_at.strftime("%m-%d %H:%M") if i.claimed_at else "",
        "timeout_at": i.timeout_at.isoformat() if i.timeout_at else "",
        "quoter_name": i.quoter.name if i.quoter else "",
        "quoted_at": i.quoted_at.strftime("%m-%d %H:%M") if i.quoted_at else "",
        "cost_version_no": i.cost_version_no, "quote_version_no": i.quote_version_no,
        "created_at": i.created_at.strftime("%Y-%m-%d %H:%M"),
    }
    if brief:
        return data
    data["remark"] = i.remark

    # 报价版本：所有能看单的人都能看（销售就在列表里看结果）
    data["quote_versions"] = [{
        "id": q.id, "version_no": q.version_no, "amount": str(q.quote_amount) if q.quote_amount else "",
        "currency": q.currency, "remark": q.remark, "status": q.status,
        "by": q.created_by.name if q.created_by else "",
        "time": q.created_at.strftime("%m-%d %H:%M"), "is_current": q.is_current,
    } for q in i.quote_versions.all()]

    if _can_see_cost(user, i):
        data["cost_versions"] = [{
            "id": c.id, "version_no": c.version_no,
            "amount": str(c.cost_amount) if c.cost_amount else "",
            "currency": c.currency, "remark": c.remark, "status": c.status,
            "by": c.created_by.name if c.created_by else "",
            "time": c.created_at.strftime("%m-%d %H:%M"), "is_current": c.is_current,
        } for c in i.cost_versions.all()]
    else:
        data["cost_versions"] = None      # 明确的 None：前端知道"无权看"，不是"没有"
    return data


def _get_inq(request, pk: int) -> Inquiry:
    inq = Inquiry.objects.select_related("sales", "claimed_by", "quoter").filter(pk=pk).first()
    if not inq:
        raise BizError("询价单不存在", code=404)
    user = request.user
    if _is_supplier(user):
        raise BizError("询价模块不对供应商开放", code=403)
    return inq


def _release_expired() -> int:
    now = timezone.now()
    expired = list(Inquiry.objects.filter(status=InquiryStatus.COSTING, timeout_at__lt=now)
                   .select_related("sales"))
    for inq in expired:
        with transaction.atomic():
            updated = Inquiry.objects.filter(
                pk=inq.id, status=InquiryStatus.COSTING, timeout_at__lt=now
            ).update(status=InquiryStatus.SUBMITTED, claimed_by=None, claimed_at=None, timeout_at=None)
            if not updated:
                continue
            inq.refresh_from_db()
            emit("inq.withdrawn", ctx={
                "inquiry_no": inq.inquiry_no, "inquiry_name": inq.inquiry_name,
                "reason": "采购领取超时，已退回公共池",
            }, receivers=[inq.claimed_by] if inq.claimed_by else [],
                ref_type="inq_inquiry", ref_id=inq.id, ref_no=inq.inquiry_no)
    return len(expired)


# ================================================================ 销售
@api_view(["GET", "POST"])
def inquiries(request):
    user = request.user
    if request.method == "POST":
        require_perm(user, "inq:inquiry:create")
        data = request.data
        no = str(data.get("inquiry_no", "")).strip()
        name = str(data.get("inquiry_name", "")).strip()
        if not no or not name:
            raise BizError("询价单号和询价单名称都是必填")
        if Inquiry.objects.filter(inquiry_no=no).exists():
            raise BizError(f"询价单号 {no} 已存在，单号全系统唯一")
        inq = Inquiry.objects.create(
            inquiry_no=no, inquiry_name=name, sales=user,
            remark=data.get("remark", ""),
        )
        audit("inq_create", module="inquiry", target_type="inq_inquiry", target_id=inq.id)
        return ok(_inq_dict(inq, user), message="询价单已创建")

    _release_expired()
    scope = request.query_params.get("scope", "mine")
    qs = Inquiry.objects.select_related("sales", "claimed_by", "quoter").filter(deleted_at__isnull=True)
    if scope == "pool":
        require_perm(user, "inq:cost:create")
        qs = qs.filter(status=InquiryStatus.SUBMITTED, claimed_by__isnull=True)
    elif scope == "quoting":
        require_perm(user, "inq:quote:create")
        qs = qs.filter(status=InquiryStatus.QUOTING)
    elif scope == "mine":
        require_perm(user, "inq:inquiry:view")
        qs = qs.filter(sales=user)
    else:
        # scope=all：询价总览，只有采购/报价/老板/管理员
        require_perm(user, "inq:process:view")
    kw = request.query_params.get("keyword", "").strip()
    if kw:
        qs = qs.filter(Q(inquiry_no__icontains=kw) | Q(inquiry_name__icontains=kw)
                       | Q(sales__name__icontains=kw))
    st = request.query_params.get("status", "").strip()
    if st and st != "all":
        qs = qs.filter(status=st)
    return ok(paginate(qs.order_by("-updated_at"), request, lambda x: _inq_dict(x, user, brief=True)))


@api_view(["GET", "PUT", "DELETE"])
def inquiry_detail(request, pk: int):
    inq = _get_inq(request, pk)
    user = request.user
    if request.method == "GET":
        if not (user.has_perm_code("inq:process:view") or inq.sales_id == user.id):
            raise BizError("无权查看该询价单", code=403)
        return ok({
            **_inq_dict(inq, user),
            "can_edit": inq.sales_id == user.id and inq.status in (
                InquiryStatus.DRAFT, InquiryStatus.SUBMITTED, InquiryStatus.WITHDRAWN),
            "can_claim": (inq.status == InquiryStatus.SUBMITTED and user.has_perm_code("inq:cost:create")),
            "can_cost": (user.has_perm_code("inq:cost:create")
                         and inq.status in (InquiryStatus.COSTING, InquiryStatus.QUOTING)
                         and inq.claimed_by_id == user.id if inq.status == InquiryStatus.COSTING else
                         user.has_perm_code("inq:cost:create") and inq.status == InquiryStatus.QUOTING),
            "can_quote": (user.has_perm_code("inq:quote:create")
                          and inq.status in (InquiryStatus.QUOTING, InquiryStatus.QUOTED)),
        })

    if request.method == "PUT":
        require_perm(user, "inq:inquiry:edit")
        if inq.sales_id != user.id:
            raise BizError("只有提交人可以编辑", code=403)
        if inq.status not in (InquiryStatus.DRAFT, InquiryStatus.SUBMITTED, InquiryStatus.WITHDRAWN):
            raise BizError(f"当前状态「{inq.get_status_display()}」不可编辑；采购已领取则不能改")
        no = str(request.data.get("inquiry_no", "") or "").strip()
        if no and no != inq.inquiry_no:
            if Inquiry.objects.filter(inquiry_no=no, deleted_at__isnull=True).exclude(pk=inq.pk).exists():
                raise BizError(f"询价单号 {no} 已存在，单号全系统唯一")
            inq.inquiry_no = no
        inq.inquiry_name = request.data.get("inquiry_name", inq.inquiry_name)
        inq.remark = request.data.get("remark", inq.remark)
        inq.save(update_fields=["inquiry_no", "inquiry_name", "remark", "updated_at"])
        return ok(_inq_dict(inq, user), message="已保存")

    require_perm(user, "inq:inquiry:edit")
    if inq.status not in (InquiryStatus.DRAFT, InquiryStatus.WITHDRAWN):
        raise BizError("只有草稿或已撤回的询价单可以删除；采购已领取则不能删")
    inq.deleted_at = timezone.now()
    inq.save(update_fields=["deleted_at"])
    audit("inq_delete", module="inquiry", target_type="inq_inquiry", target_id=inq.id,
          detail={"inquiry_no": inq.inquiry_no})
    return ok(message="已删除")


@api_view(["POST"])
def inquiry_submit(request, pk: int):
    inq = _get_inq(request, pk)
    require_perm(request.user, "inq:inquiry:submit")
    if inq.sales_id != request.user.id:
        raise BizError("只有提交人可以提交", code=403)
    if inq.status not in (InquiryStatus.DRAFT, InquiryStatus.WITHDRAWN):
        raise BizError(f"当前状态「{inq.get_status_display()}」不能提交")
    inq.status = InquiryStatus.SUBMITTED
    inq.submitted_at = timezone.now()
    inq.save()
    emit("inq.submitted", ctx={
        "inquiry_no": inq.inquiry_no, "inquiry_name": inq.inquiry_name,
        "sales_name": inq.sales.name,
        "attach_count": _attach_count("inq_sales", inq.id),
    }, receivers=_role_users("purchaser"), ref_type="inq_inquiry",
        ref_id=inq.id, ref_no=inq.inquiry_no)
    audit("inq_submit", module="inquiry", target_type="inq_inquiry", target_id=inq.id)
    return ok(_inq_dict(inq, request.user, brief=True), message="已提交，等待采购领取")


def _attach_count(biz_type: str, biz_id: int) -> int:
    from apps.core.models import Attachment
    return Attachment.objects.filter(biz_type=biz_type, biz_id=biz_id).count()


@api_view(["POST"])
def inquiry_withdraw(request, pk: int):
    inq = _get_inq(request, pk)
    user = request.user
    require_perm(user, "inq:inquiry:withdraw")
    if inq.sales_id != user.id:
        raise BizError("只有提交人可以撤回", code=403)
    if inq.status != InquiryStatus.SUBMITTED:
        raise BizError("只有「待采购领取」状态可以撤回")
    inq.status = InquiryStatus.WITHDRAWN
    inq.save(update_fields=["status", "updated_at"])
    emit("inq.withdrawn", ctx={
        "inquiry_no": inq.inquiry_no, "inquiry_name": inq.inquiry_name,
        "reason": f"销售 {user.name} 撤回了询价单",
    }, receivers=_role_users("purchaser"), ref_type="inq_inquiry",
        ref_id=inq.id, ref_no=inq.inquiry_no)
    return ok(_inq_dict(inq, user, brief=True), message="已撤回")


# ================================================================ 采购
@api_view(["POST"])
def inquiry_claim(request, pk: int):
    inq = _get_inq(request, pk)
    require_perm(request.user, "inq:cost:create")
    if inq.status != InquiryStatus.SUBMITTED or inq.claimed_by_id:
        raise BizError("任务已被别人领取或不在公共池")
    timeout_min = int(settings.TASK_TIMEOUT_INQUIRY_MINUTES)
    updated = Inquiry.objects.filter(
        pk=inq.id, status=InquiryStatus.SUBMITTED, claimed_by__isnull=True,
    ).update(claimed_by=request.user.id, claimed_at=timezone.now(),
             status=InquiryStatus.COSTING,
             timeout_at=timezone.now() + timezone.timedelta(minutes=timeout_min))
    if not updated:
        raise BizError("任务刚被别人领取了，请刷新列表")
    inq.refresh_from_db()
    return ok(_inq_dict(inq, request.user, brief=True),
              message=f"已领取，请在 {timeout_min // 60} 小时内提交成本")


@api_view(["POST"])
def inquiry_release(request, pk: int):
    inq = _get_inq(request, pk)
    require_perm(request.user, "inq:cost:create")
    if inq.status != InquiryStatus.COSTING or inq.claimed_by_id != request.user.id:
        raise BizError("只有你领取中的任务可以退回公共池")
    inq.status = InquiryStatus.SUBMITTED
    inq.claimed_by = None
    inq.claimed_at = None
    inq.timeout_at = None
    inq.save(update_fields=["status", "claimed_by", "claimed_at", "timeout_at", "updated_at"])
    return ok(_inq_dict(inq, request.user, brief=True), message="已退回公共池")


def _parse_amount(v):
    if v in (None, ""):
        return None
    try:
        return Decimal(str(v))
    except (InvalidOperation, ValueError):
        raise BizError("金额必须是数字")


@api_view(["POST"])
def cost_submit(request, pk: int):
    inq = _get_inq(request, pk)
    user = request.user
    require_perm(user, "inq:cost:create")
    if inq.status == InquiryStatus.QUOTING:
        raise BizError("该单已进入待报价；要改成本请先撤回上次成本提交")
    if inq.status != InquiryStatus.COSTING or inq.claimed_by_id != user.id:
        raise BizError("任务不在你名下，不能提交成本")
    data = request.data
    with transaction.atomic():
        max_no = inq.cost_versions.aggregate(m=models_max())["m"] or 0
        InquiryCostVersion.objects.filter(inquiry=inq, is_current=True).update(
            is_current=False, status=VersionStatus.SUPERSEDED)
        ver = InquiryCostVersion.objects.create(
            inquiry=inq, version_no=max_no + 1, is_current=True,
            cost_amount=_parse_amount(data.get("amount")),
            currency=data.get("currency", "CNY"), remark=data.get("remark", ""),
            status=VersionStatus.SUBMITTED, created_by=user,
        )
        inq.cost_version_no = ver.version_no
        inq.status = InquiryStatus.QUOTING
        inq.timeout_at = None
        inq.save(update_fields=["cost_version_no", "status", "timeout_at", "updated_at"])
    emit("inq.cost_submitted", ctx={
        "inquiry_no": inq.inquiry_no, "inquiry_name": inq.inquiry_name,
        "version": ver.version_no, "cost_by": user.name,
    }, receivers=_role_users("quoter"), ref_type="inq_inquiry",
        ref_id=inq.id, ref_no=inq.inquiry_no)
    audit("inq_cost", module="inquiry", target_type="inq_inquiry", target_id=inq.id,
          detail={"version": ver.version_no})
    return ok(_inq_dict(inq, user), message=f"成本 v{ver.version_no} 已提交，进入待报价")


@api_view(["POST"])
def cost_withdraw(request, pk: int):
    """报价员还没报价时，采购可撤回本次成本，回到处理中改了再交。"""
    inq = _get_inq(request, pk)
    user = request.user
    require_perm(user, "inq:cost:create")
    if inq.status != InquiryStatus.QUOTING:
        raise BizError("只有「待报价」状态可以撤回成本")
    latest = inq.cost_versions.filter(is_current=True).first()
    if not latest or latest.created_by_id != user.id:
        raise BizError("只有最新成本的提交人可以撤回")
    latest.is_current = False
    latest.status = VersionStatus.DRAFT
    latest.save(update_fields=["is_current", "status"])
    inq.cost_version_no = inq.cost_versions.filter(status=VersionStatus.SUBMITTED).count()
    inq.status = InquiryStatus.COSTING
    inq.claimed_by = user
    inq.claimed_at = timezone.now()
    inq.timeout_at = timezone.now() + timezone.timedelta(minutes=int(settings.TASK_TIMEOUT_INQUIRY_MINUTES))
    inq.save(update_fields=["cost_version_no", "status", "claimed_by", "claimed_at", "timeout_at", "updated_at"])
    return ok(_inq_dict(inq, user), message="已撤回成本，回到处理中")


def models_max():
    from django.db.models import Max
    return Max("version_no")


# ================================================================ 报价员
@api_view(["POST"])
def quote_submit(request, pk: int):
    inq = _get_inq(request, pk)
    user = request.user
    require_perm(user, "inq:quote:create")
    if inq.status not in (InquiryStatus.QUOTING, InquiryStatus.QUOTED):
        raise BizError("当前状态不能报价（等采购提交成本后才会进入待报价）")
    data = request.data
    with transaction.atomic():
        max_no = inq.quote_versions.aggregate(m=models_max())["m"] or 0
        InquiryQuoteVersion.objects.filter(inquiry=inq, is_current=True).update(
            is_current=False, status=VersionStatus.SUPERSEDED)
        ver = InquiryQuoteVersion.objects.create(
            inquiry=inq, version_no=max_no + 1, is_current=True,
            quote_amount=_parse_amount(data.get("amount")),
            currency=data.get("currency", "USD"), remark=data.get("remark", ""),
            status=VersionStatus.SUBMITTED, created_by=user,
        )
        inq.quote_version_no = ver.version_no
        inq.status = InquiryStatus.QUOTED
        inq.quoter = user
        inq.quoted_at = timezone.now()
        inq.save(update_fields=["quote_version_no", "status", "quoter", "quoted_at", "updated_at"])
    emit("inq.quoted", ctx={
        "inquiry_no": inq.inquiry_no, "inquiry_name": inq.inquiry_name,
        "version": ver.version_no,
    }, receivers=[inq.sales], ref_type="inq_inquiry", ref_id=inq.id, ref_no=inq.inquiry_no)
    audit("inq_quote", module="inquiry", target_type="inq_inquiry", target_id=inq.id,
          detail={"version": ver.version_no})
    return ok(_inq_dict(inq, user), message=f"报价 v{ver.version_no} 已提交，销售已收到通知")


def _role_users(role_code: str):
    from apps.core.models import SysRole, SysUser, SysUserRole
    role = SysRole.objects.filter(code=role_code).first()
    if not role:
        return []
    return list(SysUser.objects.filter(
        pk__in=SysUserRole.objects.filter(role=role).values("user_id"),
        status="active", deleted_at__isnull=True))
