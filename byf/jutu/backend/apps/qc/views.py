"""质检业务接口。

供应商：建/改/删草稿 → 提交（校验字段模板）→ 撤回 → 查进度
质检员：公共池（自动释放超时）→ 原子领取 → 退回公共池 → 逐产品行给结论（支持部分退回）
"""
from __future__ import annotations

from decimal import Decimal, InvalidOperation

from django.conf import settings
from django.db import transaction
from django.db.models import Count, Q
from django.utils import timezone
from rest_framework.decorators import api_view

from apps.core.exceptions import BizError, ok
from apps.core.permissions import require_perm
from apps.core.services import audit, paginate
from apps.notify.services import emit
from apps.product.models import Product
from apps.qc.models import (ItemResult, QcDoc, QcDocItem, QcDocStatus, QcFieldGroup,
                            QcFieldType, QcReviewLog)


def _is_supplier(user) -> bool:
    return user.user_type == "supplier"


def _doc_dict(d: QcDoc, brief: bool = False) -> dict:
    data = {
        "id": d.id, "doc_no": d.doc_no,
        "supplier_id": d.supplier_id, "supplier_name": d.supplier.name,
        "submitter_name": d.submitter.name,
        "status": d.status, "remark": d.remark,
        "submitted_at": d.submitted_at.strftime("%m-%d %H:%M") if d.submitted_at else "",
        "claimed_by": d.claimed_by_id, "claimed_by_name": d.claimed_by.name if d.claimed_by else "",
        "claimed_at": d.claimed_at.strftime("%m-%d %H:%M") if d.claimed_at else "",
        "timeout_at": d.timeout_at.isoformat() if d.timeout_at else "",
        "reviewed_at": d.reviewed_at.strftime("%m-%d %H:%M") if d.reviewed_at else "",
        "reviewer_name": d.reviewer.name if d.reviewer else "",
        "total_items": d.total_items, "passed_items": d.passed_items, "rejected_items": d.rejected_items,
        "created_at": d.created_at.strftime("%Y-%m-%d %H:%M"),
    }
    if not brief:
        data["doc_values"] = d.doc_values
    return data


def _item_dict(i: QcDocItem) -> dict:
    return {
        "id": i.id, "seq": i.seq, "product_id": i.product_id,
        "product_code": i.product_code, "product_name": i.product_name,
        "family_name": i.family_name, "spec": i.spec_snapshot,
        "batch_no": i.batch_no, "field_values": i.field_values,
        "result": i.result, "reject_reason": i.reject_reason,
        "reviewed_by_name": i.reviewed_by.name if i.reviewed_by else "",
        "reviewed_at": i.reviewed_at.strftime("%m-%d %H:%M") if i.reviewed_at else "",
    }


def _get_doc_checked(request, pk: int) -> QcDoc:
    doc = QcDoc.objects.select_related("supplier", "submitter", "claimed_by").filter(pk=pk).first()
    if not doc:
        raise BizError("质检资料不存在", code=404)
    user = request.user
    if _is_supplier(user):
        if doc.supplier_id != user.supplier_id:
            raise BizError("无权查看该资料", code=403)
    return doc


# ================================================================ 供应商侧
@api_view(["GET", "POST"])
def docs(request):
    user = request.user
    if request.method == "POST":
        require_perm(user, "qc:doc:create")
        if not _is_supplier(user):
            raise BizError("只有供应商账号可以上传质检资料", code=403)
        data = request.data
        doc_no = str(data.get("doc_no", "")).strip()
        if not doc_no:
            raise BizError("合同号必填")
        if QcDoc.objects.filter(doc_no=doc_no).exists():
            raise BizError(f"合同号 {doc_no} 已存在，请到列表里编辑那份资料，不要重复新建")

        with transaction.atomic():
            doc = QcDoc.objects.create(
                doc_no=doc_no, supplier=user.supplier, submitter=user,
                doc_values=data.get("doc_values") or {}, remark=data.get("remark", ""),
            )
            _save_items(doc, data.get("items") or [])
            _log(doc, "创建草稿", operator=user)
        audit("qc_doc_create", module="qc", target_type="qc_doc", target_id=doc.id,
              detail={"doc_no": doc_no})
        return ok({**_doc_dict(doc), "items": [_item_dict(i) for i in doc.items.all()]},
                  message="草稿已保存")

    # 列表：供应商看自己；质检员看全部（配合 scope 参数）
    require_perm(user, "qc:doc:view")
    qs = QcDoc.objects.select_related("supplier", "submitter", "claimed_by").filter(deleted_at__isnull=True)
    if _is_supplier(user):
        qs = qs.filter(supplier_id=user.supplier_id)
    kw = request.query_params.get("keyword", "").strip()
    if kw:
        qs = qs.filter(Q(doc_no__icontains=kw) | Q(supplier__name__icontains=kw))
    # 状态统计（不含状态筛选，含关键字/范围筛选），供页面顶部统计卡片使用
    stat_rows = qs.values("status").annotate(c=Count("id"))
    stats = {"all": sum(r["c"] for r in stat_rows), **{r["status"]: r["c"] for r in stat_rows}}
    st = request.query_params.get("status", "").strip()
    if st and st != "all":
        qs = qs.filter(status=st)
    if request.query_params.get("mine") == "1":
        qs = qs.filter(claimed_by=user)
    if request.query_params.get("pool") == "1":
        qs = qs.filter(status=QcDocStatus.SUBMITTED, claimed_by__isnull=True)
    data = paginate(qs.order_by("-updated_at"), request, _doc_dict)
    data["stats"] = stats
    return ok(data)


def _save_items(doc: QcDoc, rows: list[dict]) -> None:
    """草稿阶段整表替换：简单、可预期，审核中的资料根本进不到这里。"""
    doc.items.all().delete()
    seen = set()
    for seq, row in enumerate(rows, start=1):
        prod = Product.objects.select_related("family").filter(
            pk=row.get("product_id"), is_current=True).first()
        if not prod:
            raise BizError(f"第 {seq} 行产品不存在或已停用")
        batch = str(row.get("batch_no", "")).strip()
        if not batch:
            raise BizError(f"第 {seq} 行（{prod.code}）批次号必填")
        key = (prod.id, batch)
        if key in seen:
            raise BizError(f"第 {seq} 行重复：{prod.code} × 批次 {batch}")
        seen.add(key)
        QcDocItem.objects.create(
            doc=doc, seq=seq, product=prod,
            product_code=prod.code, product_name=prod.name,
            family_name=prod.family.name, spec_snapshot=prod.spec_json or {},
            batch_no=batch, field_values=row.get("field_values") or {},
        )
    doc.total_items = len(seen)
    doc.save(update_fields=["total_items", "updated_at"])


def _validate_values(doc: QcDoc) -> None:
    """提交前按字段模板校验：必填、数值范围、类型。"""
    from apps.qc.models import QcField

    errors: list[str] = []
    fam_ids = {it.product.family_id for it in doc.items.select_related("product")}
    fields_by_fam: dict[int, list] = {}
    for f in QcField.objects.filter(family_id__in=fam_ids, status="enabled"):
        fields_by_fam.setdefault(f.family_id, []).append(f)

    for fam_id, fam_fields in fields_by_fam.items():
        for f in fam_fields:
            if f.fgroup == QcFieldGroup.DOC and f.required:
                if (doc.doc_values or {}).get(f.code) in (None, ""):
                    errors.append(f"单据级「{f.label}」必填")

    for it in doc.items.all():
        for f in fields_by_fam.get(it.product.family_id, []):
            if f.fgroup == QcFieldGroup.DOC:
                continue
            v = (it.field_values or {}).get(f.code)
            if f.required and v in (None, ""):
                errors.append(f"{it.product_code}×批次{it.batch_no}：「{f.label}」必填")
                continue
            if v in (None, ""):
                continue
            if f.ftype == QcFieldType.NUMBER:
                try:
                    num = Decimal(str(v))
                except (InvalidOperation, ValueError):
                    errors.append(f"{it.product_code}×批次{it.batch_no}：「{f.label}」必须是数字")
                    continue
                if f.min_value is not None and num < f.min_value:
                    errors.append(f"{it.product_code}×批次{it.batch_no}：「{f.label}」低于下限 {f.min_value}")
                if f.max_value is not None and num > f.max_value:
                    errors.append(f"{it.product_code}×批次{it.batch_no}：「{f.label}」超过上限 {f.max_value}")
    if errors:
        raise BizError("；".join(errors[:8]) + ("…" if len(errors) > 8 else ""))


@api_view(["GET", "PUT", "DELETE"])
def doc_detail(request, pk: int):
    doc = _get_doc_checked(request, pk)
    if request.method == "GET":
        items = [_item_dict(i) for i in doc.items.all()]
        return ok({
            **_doc_dict(doc),
            "items": items,
            "logs": [{
                "action": lg.action, "result": lg.result, "reason": lg.reason,
                "operator": lg.operator_name, "time": lg.created_at.strftime("%m-%d %H:%M"),
                "item": f"{lg.item.product_code}×批次{lg.item.batch_no}" if lg.item else "",
            } for lg in doc.logs.all()[:50]],
            "can_edit": doc.status in (QcDocStatus.DRAFT, QcDocStatus.WITHDRAWN,
                                       QcDocStatus.REJECTED, QcDocStatus.PARTIAL_PASSED),
            "can_review": (doc.status == QcDocStatus.REVIEWING
                           and doc.claimed_by_id == request.user.id),
        })

    user = request.user
    if request.method == "PUT":
        require_perm(user, "qc:doc:edit")
        if not _is_supplier(user) or doc.submitter_id != user.id:
            raise BizError("只有提交人可以编辑", code=403)
        if doc.status not in (QcDocStatus.DRAFT, QcDocStatus.WITHDRAWN,
                              QcDocStatus.REJECTED, QcDocStatus.PARTIAL_PASSED):
            raise BizError(f"当前状态「{doc.get_status_display()}」不可编辑")
        data = request.data
        doc.doc_values = data.get("doc_values") or doc.doc_values
        doc.remark = data.get("remark", doc.remark)
        doc.save(update_fields=["doc_values", "remark", "updated_at"])
        if "items" in data:
            rejected_ids = set(doc.items.filter(result=ItemResult.REJECTED).values_list("id", flat=True))
            rows = data["items"]
            if doc.status in (QcDocStatus.REJECTED, QcDocStatus.PARTIAL_PASSED):
                # 退回整改：只允许改被退回的行，通过的行保护起来
                editable = {r.get("id") for r in rows if r.get("id") in rejected_ids}
                _save_items_partial(doc, rows, editable)
            else:
                _save_items(doc, rows)
        _log(doc, "编辑保存", operator=user)
        return ok(_doc_dict(doc), message="已保存")

    require_perm(user, "qc:doc:delete")
    if doc.status != QcDocStatus.DRAFT:
        raise BizError("只有草稿可以删除")
    doc.deleted_at = timezone.now()
    doc.save(update_fields=["deleted_at"])
    audit("qc_doc_delete", module="qc", target_type="qc_doc", target_id=doc.id)
    return ok(message="已删除")


def _save_items_partial(doc: QcDoc, rows: list[dict], editable_ids: set) -> None:
    """部分退回后的整改：被退回的行可改字段值/批次号；不带 id 的新行允许追加；通过行原样保留。"""
    seq = doc.items.count()
    for row in rows:
        if not row.get("id"):                       # 整改时补一行新产品
            prod = Product.objects.select_related("family").filter(
                pk=row.get("product_id"), is_current=True).first()
            if not prod:
                raise BizError("新增产品行不存在或已停用")
            batch = str(row.get("batch_no", "")).strip()
            if not batch:
                raise BizError(f"新增行（{prod.code}）批次号必填")
            if doc.items.filter(product_id=prod.id, batch_no=batch).exists():
                raise BizError(f"{prod.code} × 批次{batch} 已存在，请直接改那一行")
            seq += 1
            QcDocItem.objects.create(
                doc=doc, seq=seq, product=prod, product_code=prod.code,
                product_name=prod.name, family_name=prod.family.name,
                spec_snapshot=prod.spec_json or {}, batch_no=batch,
                field_values=row.get("field_values") or {},
            )
            continue
        if row["id"] not in editable_ids:
            continue
        item = doc.items.filter(pk=row["id"]).first()
        if not item:
            continue
        item.field_values = row.get("field_values") or item.field_values
        new_batch = str(row.get("batch_no", "")).strip()
        if new_batch and new_batch != item.batch_no:
            if doc.items.filter(product_id=item.product_id, batch_no=new_batch).exclude(pk=item.id).exists():
                raise BizError(f"批次号 {new_batch} 已被其他行占用")
            item.batch_no = new_batch
        item.result = ItemResult.PENDING
        item.reject_reason = ""
        item.save()
    doc.total_items = doc.items.count()
    doc.save(update_fields=["total_items", "updated_at"])


@api_view(["POST"])
def doc_submit(request, pk: int):
    doc = _get_doc_checked(request, pk)
    require_perm(request.user, "qc:doc:submit")
    if doc.submitter_id != request.user.id:
        raise BizError("只有提交人可以提交", code=403)
    if doc.status not in (QcDocStatus.DRAFT, QcDocStatus.WITHDRAWN,
                          QcDocStatus.REJECTED, QcDocStatus.PARTIAL_PASSED):
        raise BizError(f"当前状态「{doc.get_status_display()}」不能提交")
    if not doc.items.exists():
        raise BizError("至少要有一行产品")
    was_partial = doc.status == QcDocStatus.PARTIAL_PASSED
    _validate_values(doc)
    doc.status = QcDocStatus.SUBMITTED
    doc.submitted_at = timezone.now()
    doc.claimed_by = None
    doc.claimed_at = None
    doc.timeout_at = None
    doc.save()
    # 部分通过后的重新提交：只重置被退回的行，已通过的结论保留
    if was_partial:
        doc.items.filter(result=ItemResult.REJECTED).update(
            result=ItemResult.PENDING, reject_reason="", reviewed_by=None, reviewed_at=None)
    else:
        doc.items.update(result=ItemResult.PENDING, reject_reason="",
                         reviewed_by=None, reviewed_at=None)
    doc.recalc()
    _log(doc, "提交审核", operator=request.user)

    receivers = _role_users("inspector")
    emit("qc.submitted", ctx={
        "doc_no": doc.doc_no, "supplier_name": doc.supplier.name,
        "item_count": doc.total_items, "submitter": doc.submitter.name,
    }, receivers=receivers, ref_type="qc_doc", ref_id=doc.id, ref_no=doc.doc_no)
    return ok(_doc_dict(doc), message="已提交，等待质检员领取")


def _role_users(role_code: str):
    """该角色下的所有在职用户。"""
    from apps.core.models import SysRole, SysUser, SysUserRole
    role = SysRole.objects.filter(code=role_code).first()
    if not role:
        return []
    return list(SysUser.objects.filter(
        pk__in=SysUserRole.objects.filter(role=role).values("user_id"),
        status="active", deleted_at__isnull=True))


@api_view(["POST"])
def doc_withdraw(request, pk: int):
    doc = _get_doc_checked(request, pk)
    require_perm(request.user, "qc:doc:withdraw")
    if doc.submitter_id != request.user.id:
        raise BizError("只有提交人可以撤回", code=403)
    if doc.status != QcDocStatus.SUBMITTED:
        raise BizError("只有「待领取」状态可以撤回；质检员已领取的请联系质检员退回")
    doc.status = QcDocStatus.WITHDRAWN
    doc.save(update_fields=["status", "updated_at"])
    _log(doc, "提交人撤回", operator=request.user)
    return ok(_doc_dict(doc), message="已撤回，可修改后重新提交")


# ================================================================ 质检员侧
def _release_expired() -> int:
    """超时未提交结论的任务自动回池。放在公共池列表接口里顺手做，幂等且无定时器依赖。"""
    now = timezone.now()
    expired = list(QcDoc.objects.filter(status=QcDocStatus.REVIEWING, timeout_at__lt=now)
                   .select_related("supplier"))
    for doc in expired:
        with transaction.atomic():
            updated = QcDoc.objects.filter(
                pk=doc.id, status=QcDocStatus.REVIEWING, timeout_at__lt=now
            ).update(status=QcDocStatus.SUBMITTED, claimed_by=None, claimed_at=None, timeout_at=None)
            if not updated:
                continue
            doc.refresh_from_db()
            _log(doc, "超时自动释放回公共池", operator=None, reason="超过领取时限未提交结论")
            emit("qc.released", ctx={
                "doc_no": doc.doc_no, "supplier_name": doc.supplier.name,
                "reason": "超过领取时限未提交结论，已退回公共池",
            }, receivers=[doc.claimed_by] if doc.claimed_by else [],
                ref_type="qc_doc", ref_id=doc.id, ref_no=doc.doc_no)
    return len(expired)


@api_view(["GET"])
def pool(request):
    require_perm(request.user, "qc:doc:view")
    _release_expired()
    qs = (QcDoc.objects.select_related("supplier", "submitter")
          .filter(status=QcDocStatus.SUBMITTED, claimed_by__isnull=True, deleted_at__isnull=True)
          .order_by("submitted_at"))
    data = paginate(qs, request, _doc_dict)
    data["stats"] = {
        "waiting": qs.count(),
        "mine": QcDoc.objects.filter(claimed_by=request.user, status=QcDocStatus.REVIEWING,
                                     deleted_at__isnull=True).count(),
    }
    return ok(data)


@api_view(["POST"])
def doc_claim(request, pk: int):
    doc = _get_doc_checked(request, pk)
    require_perm(request.user, "qc:doc:claim")
    if doc.status != QcDocStatus.SUBMITTED or doc.claimed_by_id:
        raise BizError("任务已被别人领取或不在公共池")
    timeout_min = int(settings.TASK_TIMEOUT_QC_MINUTES)
    with transaction.atomic():
        # 条件 UPDATE 保证原子性：两个人同时点只有一个成功
        updated = QcDoc.objects.filter(
            pk=doc.id, status=QcDocStatus.SUBMITTED, claimed_by__isnull=True,
        ).update(claimed_by=request.user.id, claimed_at=timezone.now(),
                 status=QcDocStatus.REVIEWING,
                 timeout_at=timezone.now() + timezone.timedelta(minutes=timeout_min))
    if not updated:
        raise BizError("任务刚被别人领取了，请刷新列表")
    doc.refresh_from_db()
    _log(doc, "领取任务", operator=request.user)
    return ok({**_doc_dict(doc), "items": [_item_dict(i) for i in doc.items.all()]},
              message=f"已领取，请在 {timeout_min // 60} 小时内完成审核")


@api_view(["POST"])
def doc_release(request, pk: int):
    doc = _get_doc_checked(request, pk)
    require_perm(request.user, "qc:doc:release")
    if doc.status != QcDocStatus.REVIEWING or doc.claimed_by_id != request.user.id:
        raise BizError("只有你领取中的任务可以退回公共池")
    doc.status = QcDocStatus.SUBMITTED
    doc.claimed_by = None
    doc.claimed_at = None
    doc.timeout_at = None
    doc.save(update_fields=["status", "claimed_by", "claimed_at", "timeout_at", "updated_at"])
    _log(doc, "退回公共池", operator=request.user, reason="领取人主动放弃，已填内容保留")
    return ok(_doc_dict(doc), message="已退回公共池")


@api_view(["POST"])
def doc_review(request, pk: int):
    doc = _get_doc_checked(request, pk)
    require_perm(request.user, "qc:doc:review")
    if doc.status != QcDocStatus.REVIEWING or doc.claimed_by_id != request.user.id:
        raise BizError("任务不在你名下，不能给结论")
    results = request.data.get("results") or []
    if not results:
        raise BizError("请至少给一行产品结论")

    with transaction.atomic():
        items = {i.id: i for i in doc.items.all()}
        for row in results:
            item = items.get(row.get("item_id"))
            if not item:
                raise BizError(f"产品行 {row.get('item_id')} 不存在")
            result = row.get("result")
            if result not in (ItemResult.PASSED, ItemResult.REJECTED):
                raise BizError("结论只能是 passed / rejected")
            reason = str(row.get("reason", "")).strip()
            if result == ItemResult.REJECTED and not reason:
                raise BizError(f"{item.product_code} × 批次{item.batch_no}：退回必须写明原因")
            item.result = result
            item.reject_reason = reason
            item.reviewed_by = request.user
            item.reviewed_at = timezone.now()
            item.save()
            _log(doc, "给出结论", result=result, reason=reason, operator=request.user, item=item)
        doc.recalc()
        _log(doc, "审核完成", result=doc.status, operator=request.user)

    doc.refresh_from_db()
    receivers = [doc.submitter]
    if doc.status == QcDocStatus.PASSED:
        scene, ctx = "qc.passed", {
            "doc_no": doc.doc_no, "item_count": doc.total_items,
            "operator": request.user.name, "time": timezone.localtime().strftime("%Y-%m-%d %H:%M"),
        }
    else:
        rejected = [f"{i.product_code}×批次{i.batch_no}" for i in doc.items.filter(result=ItemResult.REJECTED)]
        scene, ctx = "qc.rejected", {
            "doc_no": doc.doc_no, "rejected_count": len(rejected),
            "rejected_products": "、".join(rejected),
            "reason": "；".join(i.reject_reason for i in doc.items.filter(result=ItemResult.REJECTED)),
            "operator": request.user.name, "time": timezone.localtime().strftime("%Y-%m-%d %H:%M"),
        }
    emit(scene, ctx=ctx, receivers=receivers, ref_type="qc_doc", ref_id=doc.id, ref_no=doc.doc_no)
    audit("qc_review", module="qc", target_type="qc_doc", target_id=doc.id,
          detail={"result": doc.status})
    return ok({**_doc_dict(doc), "items": [_item_dict(i) for i in doc.items.all()]},
              message=f"审核完成：{doc.get_status_display()}")


def _log(doc: QcDoc, action: str, result: str = "", reason: str = "",
         operator=None, item=None) -> None:
    QcReviewLog.objects.create(
        doc=doc, item=item, action=action, result=result, reason=reason,
        operator=operator, operator_name=operator.name if operator else "系统",
    )
