"""材料价格接口。全平台共用一份数据，权限码统一为 material:price:view。

所有写操作落审计日志；报价单材料价只有核准（approved）后才进入核算与走势。
"""
from __future__ import annotations

import datetime as dt
from decimal import Decimal, InvalidOperation

from django.db import transaction
from rest_framework.decorators import api_view

from apps.core.exceptions import BizError, ok
from apps.core.permissions import require_perm
from apps.core.services import audit
from apps.material.models import (ActualDeal, DataKind, FreightRoute, MaterialGrade,
                                  MarketPrice, QuoteMaterialPrice, QuoteStatus)

PERM = "material:price:view"


# ---------------------------------------------------------------- 解析工具
def _dec(value, label: str, required: bool = True) -> Decimal | None:
    if value is None or str(value).strip() == "":
        if required:
            raise BizError(f"请填写{label}")
        return None
    try:
        num = Decimal(str(value).strip())
    except (InvalidOperation, ValueError):
        raise BizError(f"{label}格式不正确")
    if num < 0:
        raise BizError(f"{label}不能为负数")
    return num


def _int(value, label: str) -> int | None:
    if value is None or str(value).strip() == "":
        return None
    try:
        return int(str(value).strip())
    except ValueError:
        raise BizError(f"{label}格式不正确")


def _date(value, label: str, required: bool = True) -> dt.date | None:
    if value is None or str(value).strip() == "":
        if required:
            raise BizError(f"请填写{label}")
        return None
    try:
        return dt.date.fromisoformat(str(value).strip()[:10])
    except ValueError:
        raise BizError(f"{label}格式不正确，应为 YYYY-MM-DD")


def _grade(pk, label: str = "牌号") -> MaterialGrade:
    gid = _int(pk, label)
    if not gid:
        raise BizError(f"请选择{label}")
    g = MaterialGrade.objects.filter(pk=gid, status="enabled").first()
    if not g:
        raise BizError(f"{label}不存在")
    return g


def _f(v) -> float | None:
    return None if v is None else float(v)


def _grade_dict(g: MaterialGrade) -> dict:
    return {
        "id": g.id, "name": g.name, "category": g.category, "standard": g.standard,
        "common_spec": g.common_spec, "is_common": g.is_common,
    }


def _price_dict(p: MarketPrice) -> dict:
    return {
        "id": p.id, "grade_id": p.grade_id, "region": p.region, "market": p.market,
        "mill": p.mill, "spec": p.spec, "process": p.process, "basis": p.basis,
        "price": _f(p.price), "quote_date": p.quote_date.isoformat(),
        "kind": p.data_kind, "src": p.source_note, "by": p.created_by.name if p.created_by else "",
    }


def _quote_dict(q: QuoteMaterialPrice) -> dict:
    return {
        "id": q.id, "grade_id": q.grade_id, "quote_no": q.quote_no, "region": q.region,
        "spec": q.spec, "price": _f(q.price), "quote_date": q.quote_date.isoformat(),
        "note": q.note, "status": q.status,
        "reviewed_by": q.reviewed_by.name if q.reviewed_by else "",
    }


def _deal_dict(d: ActualDeal) -> dict:
    return {
        "id": d.id, "grade_id": d.grade_id, "region": d.region, "spec": d.spec,
        "price": _f(d.deal_price), "freight_paid": _f(d.freight_paid),
        "quantity": _f(d.quantity), "quote_date": d.deal_date.isoformat(), "note": d.note,
    }


def _route_dict(r: FreightRoute) -> dict:
    return {
        "id": r.id, "origin": r.origin, "destination": r.destination, "km": r.distance_km,
        "price": _f(r.estimated_price), "transport_type": r.transport_type,
    }


def _payload(request) -> dict:
    data = getattr(request, "data", None)
    return data if isinstance(data, dict) else {}


# ---------------------------------------------------------------- 读取
@api_view(["GET"])
def bootstrap(request):
    """一次拉全量数据，前端核算/走势/核准三页共用。"""
    require_perm(request.user, PERM)
    return ok({
        "grades": [_grade_dict(g) for g in MaterialGrade.objects.all()],
        "prices": [_price_dict(p) for p in MarketPrice.objects.select_related("grade", "created_by").all()],
        "quotes": [_quote_dict(q) for q in QuoteMaterialPrice.objects.select_related("grade", "reviewed_by").all()],
        "deals": [_deal_dict(d) for d in ActualDeal.objects.select_related("grade").all()],
        "routes": [_route_dict(r) for r in FreightRoute.objects.all()],
        "shared": True,
    })


@api_view(["GET"])
def export_json(request):
    """导出 JSON，字段与独立验证版一致，方便备份或对接。"""
    require_perm(request.user, PERM)
    return ok({
        "material_grade": [{
            "grade_id": g.id, "grade_name": g.name, "category": g.category,
            "standard": g.standard, "common_spec": g.common_spec,
            "is_common": 1 if g.is_common else 0, "status": 1 if g.status == "enabled" else 0,
        } for g in MaterialGrade.objects.all()],
        "market_price": [{
            "price_id": p.id, "grade_id": p.grade_id, "region": p.region, "market": p.market,
            "mill": p.mill, "spec": p.spec, "price": _f(p.price), "quote_date": p.quote_date.isoformat(),
            "data_kind": p.data_kind, "source_note": p.source_note,
        } for p in MarketPrice.objects.all()],
        "quote_material_price": [{
            "quote_price_id": q.id, "grade_id": q.grade_id, "quote_no": q.quote_no,
            "region": q.region, "spec": q.spec, "price": _f(q.price),
            "quote_date": q.quote_date.isoformat(), "note": q.note, "status": q.status,
        } for q in QuoteMaterialPrice.objects.all()],
        "actual_deal": [{
            "deal_id": d.id, "grade_id": d.grade_id, "region": d.region, "spec": d.spec,
            "deal_price": _f(d.deal_price), "freight_paid": _f(d.freight_paid),
            "quantity": _f(d.quantity), "deal_date": d.deal_date.isoformat(), "note": d.note,
        } for d in ActualDeal.objects.all()],
        "freight_route": [{
            "route_id": r.id, "origin": r.origin, "destination": r.destination,
            "distance_km": r.distance_km, "estimated_price": _f(r.estimated_price),
        } for r in FreightRoute.objects.all()],
    })


@api_view(["POST"])
@transaction.atomic
def import_json(request):
    """导入 JSON（覆盖式），按牌号名匹配，事务保证不会半截写入。"""
    require_perm(request.user, PERM)
    body = _payload(request)
    if not isinstance(body.get("material_grade"), list):
        raise BizError("格式不对，缺少 material_grade")

    grade_map = {}
    for idx, g in enumerate(body.get("material_grade") or []):
        name = str(g.get("grade_name") or "").strip()
        if not name:
            continue
        row, _ = MaterialGrade.objects.update_or_create(
            name=name,
            defaults={
                "category": str(g.get("category") or "其他"),
                "standard": str(g.get("standard") or ""),
                "common_spec": str(g.get("common_spec") or ""),
                "is_common": bool(g.get("is_common")),
                "status": "enabled" if g.get("status", 1) else "disabled",
                "sort": idx,
            },
        )
        grade_map[g.get("grade_id")] = row.id
    if not grade_map:
        raise BizError("导入文件里没有有效牌号")

    def map_gid(gid):
        rid = grade_map.get(gid)
        if not rid:
            raise BizError(f"记录引用了未知牌号：{gid}")
        return rid

    MarketPrice.objects.all().delete()
    QuoteMaterialPrice.objects.all().delete()
    ActualDeal.objects.all().delete()
    FreightRoute.objects.all().delete()

    for p in body.get("market_price") or []:
        MarketPrice.objects.create(
            grade_id=map_gid(p.get("grade_id")), region=str(p.get("region") or ""),
            market=str(p.get("market") or ""), mill=str(p.get("mill") or ""),
            spec=str(p.get("spec") or ""), price=_dec(p.get("price"), "行情价"),
            data_kind=p.get("data_kind") if p.get("data_kind") in DataKind.values else DataKind.REAL,
            source_note=str(p.get("source_note") or ""),
            quote_date=_date(p.get("quote_date"), "报价日期"), created_by=request.user,
        )
    for q in body.get("quote_material_price") or []:
        QuoteMaterialPrice.objects.create(
            grade_id=map_gid(q.get("grade_id")), quote_no=str(q.get("quote_no") or ""),
            region=str(q.get("region") or ""), spec=str(q.get("spec") or ""),
            price=_dec(q.get("price"), "报价单材料价"),
            quote_date=_date(q.get("quote_date"), "报价日期"), note=str(q.get("note") or ""),
            status=q.get("status") if q.get("status") in QuoteStatus.values else QuoteStatus.PENDING,
            created_by=request.user,
        )
    for d in body.get("actual_deal") or []:
        ActualDeal.objects.create(
            grade_id=map_gid(d.get("grade_id")), region=str(d.get("region") or ""),
            spec=str(d.get("spec") or ""), deal_price=_dec(d.get("deal_price"), "成交价"),
            freight_paid=_dec(d.get("freight_paid"), "实际运费", False),
            quantity=_dec(d.get("quantity"), "采购数量", False),
            deal_date=_date(d.get("deal_date") or d.get("quote_date"), "采购日期"),
            note=str(d.get("note") or ""), created_by=request.user,
        )
    for r in body.get("freight_route") or []:
        FreightRoute.objects.create(
            origin=str(r.get("origin") or ""), destination=str(r.get("destination") or ""),
            distance_km=_int(r.get("distance_km"), "里程"),
            estimated_price=_dec(r.get("estimated_price"), "预估运费"),
            created_by=request.user,
        )
    audit("material.import", module="material", target_type="material_data", detail={"by_import": True},
          user=request.user)
    return ok(None, message="导入成功")


# ---------------------------------------------------------------- 行情价
@api_view(["POST"])
def price_create(request):
    require_perm(request.user, PERM)
    b = _payload(request)
    region = str(b.get("region") or "").strip()
    if not region:
        raise BizError("请填写地区")
    kind = b.get("kind") or DataKind.REAL
    if kind not in DataKind.values:
        raise BizError("数据性质不正确")
    row = MarketPrice.objects.create(
        grade=_grade(b.get("grade_id")), region=region,
        market=str(b.get("market") or "").strip(), mill=str(b.get("mill") or "").strip(),
        spec=str(b.get("spec") or "").strip(), process=str(b.get("process") or "").strip(),
        basis=str(b.get("basis") or "仓库自提").strip(),
        price=_dec(b.get("price"), "含税价"), data_kind=kind,
        source_note=str(b.get("src") or "").strip(),
        quote_date=_date(b.get("quote_date"), "报价日期"), created_by=request.user,
    )
    audit("material.price.create", module="material", target_type="market_price", target_id=row.id,
          detail={"grade": row.grade.name, "price": _f(row.price)}, user=request.user)
    return ok(_price_dict(row), message="已保存行情价")


@api_view(["DELETE"])
def price_delete(request, pk: int):
    require_perm(request.user, PERM)
    row = MarketPrice.objects.filter(pk=pk).first()
    if not row:
        raise BizError("记录不存在", code=404)
    detail = {"grade": row.grade.name, "price": _f(row.price)}
    row.delete()
    audit("material.price.delete", module="material", target_type="market_price", target_id=pk,
          detail=detail, user=request.user)
    return ok(None, message="已删除")


# ---------------------------------------------------------------- 报价单材料价
@api_view(["POST"])
def quote_create(request):
    require_perm(request.user, PERM)
    b = _payload(request)
    no = str(b.get("quote_no") or "").strip()
    if not no:
        raise BizError("请填写报价单号")
    row = QuoteMaterialPrice.objects.create(
        grade=_grade(b.get("grade_id")), quote_no=no,
        region=str(b.get("region") or "").strip(), spec=str(b.get("spec") or "").strip(),
        price=_dec(b.get("price"), "材料价"),
        quote_date=_date(b.get("quote_date"), "报价日期"),
        note=str(b.get("note") or "").strip(), created_by=request.user,
    )
    audit("material.quote.create", module="material", target_type="quote_material_price", target_id=row.id,
          detail={"quote_no": no}, user=request.user)
    return ok(_quote_dict(row), message="已登记，待核准后生效")


@api_view(["POST"])
def quote_review(request, pk: int):
    require_perm(request.user, PERM)
    b = _payload(request)
    status = b.get("status")
    if status not in QuoteStatus.values:
        raise BizError("核准状态不正确")
    row = QuoteMaterialPrice.objects.filter(pk=pk).first()
    if not row:
        raise BizError("记录不存在", code=404)
    row.status = status
    row.reviewed_by = request.user
    row.reviewed_at = dt.datetime.now(dt.timezone.utc)
    row.save(update_fields=["status", "reviewed_by", "reviewed_at"])
    audit("material.quote.review", module="material", target_type="quote_material_price", target_id=pk,
          detail={"quote_no": row.quote_no, "status": status}, user=request.user)
    return ok(_quote_dict(row), message="已更新核准状态")


@api_view(["DELETE"])
def quote_delete(request, pk: int):
    require_perm(request.user, PERM)
    row = QuoteMaterialPrice.objects.filter(pk=pk).first()
    if not row:
        raise BizError("记录不存在", code=404)
    detail = {"quote_no": row.quote_no}
    row.delete()
    audit("material.quote.delete", module="material", target_type="quote_material_price", target_id=pk,
          detail=detail, user=request.user)
    return ok(None, message="已删除")


# ---------------------------------------------------------------- 成交价
@api_view(["POST"])
def deal_create(request):
    require_perm(request.user, PERM)
    b = _payload(request)
    row = ActualDeal.objects.create(
        grade=_grade(b.get("grade_id")),
        region=str(b.get("region") or "").strip(), spec=str(b.get("spec") or "").strip(),
        deal_price=_dec(b.get("price"), "成交价"),
        freight_paid=_dec(b.get("freight_paid"), "实际运费", False),
        quantity=_dec(b.get("quantity"), "采购数量", False),
        deal_date=_date(b.get("quote_date"), "采购日期"),
        note=str(b.get("note") or "").strip(), created_by=request.user,
    )
    audit("material.deal.create", module="material", target_type="actual_deal", target_id=row.id,
          detail={"grade": row.grade.name, "price": _f(row.deal_price)}, user=request.user)
    return ok(_deal_dict(row), message="已保存成交价")


@api_view(["DELETE"])
def deal_delete(request, pk: int):
    require_perm(request.user, PERM)
    row = ActualDeal.objects.filter(pk=pk).first()
    if not row:
        raise BizError("记录不存在", code=404)
    detail = {"grade": row.grade.name, "price": _f(row.deal_price)}
    row.delete()
    audit("material.deal.delete", module="material", target_type="actual_deal", target_id=pk,
          detail=detail, user=request.user)
    return ok(None, message="已删除")


# ---------------------------------------------------------------- 运费线路
@api_view(["POST"])
def route_create(request):
    require_perm(request.user, PERM)
    b = _payload(request)
    origin = str(b.get("origin") or "").strip()
    destination = str(b.get("destination") or "").strip()
    if not origin or not destination:
        raise BizError("请填写出发地和目的地")
    row = FreightRoute.objects.create(
        origin=origin, destination=destination, distance_km=_int(b.get("km"), "里程"),
        estimated_price=_dec(b.get("price"), "预估运费"), created_by=request.user,
    )
    audit("material.route.create", module="material", target_type="freight_route", target_id=row.id,
          detail={"origin": origin, "destination": destination}, user=request.user)
    return ok(_route_dict(row), message="已保存线路")


@api_view(["DELETE"])
def route_delete(request, pk: int):
    require_perm(request.user, PERM)
    row = FreightRoute.objects.filter(pk=pk).first()
    if not row:
        raise BizError("记录不存在", code=404)
    detail = {"origin": row.origin, "destination": row.destination}
    row.delete()
    audit("material.route.delete", module="material", target_type="freight_route", target_id=pk,
          detail=detail, user=request.user)
    return ok(None, message="已删除")
