"""产品族 / 产品配置 / 质检字段模板接口。"""
from decimal import Decimal, InvalidOperation

from django.db import transaction
from rest_framework.decorators import api_view

from apps.core.exceptions import BizError, ok
from apps.core.permissions import require_perm
from apps.core.services import audit, paginate
from apps.product.models import Product, ProductFamily
from apps.qc.models import QcField


def _fam_dict(f: ProductFamily) -> dict:
    return {
        "id": f.id, "code": f.code, "name": f.name, "remark": f.remark,
        "sort": f.sort, "status": f.status,
        "product_count": f.products.filter(is_current=True).count(),
        "field_count": f.qc_fields.count(),
        "created_at": f.created_at.strftime("%Y-%m-%d %H:%M"),
    }


def _prod_dict(p: Product, with_family: bool = True) -> dict:
    d = {
        "id": p.id, "code": p.code, "name": p.name, "spec": p.spec_json,
        "version": p.version, "is_current": p.is_current, "status": p.status,
        "remark": p.remark, "family_id": p.family_id, "created_at": p.created_at.strftime("%Y-%m-%d"),
    }
    if with_family:
        d["family_name"] = p.family.name
    return d


def _field_dict(f: QcField) -> dict:
    return {
        "id": f.id, "family_id": f.family_id, "fgroup": f.fgroup, "code": f.code,
        "label": f.label, "ftype": f.ftype, "required": f.required, "unit": f.unit,
        "options": f.options or [],
        "min_value": float(f.min_value) if f.min_value is not None else None,
        "max_value": float(f.max_value) if f.max_value is not None else None,
        "placeholder": f.placeholder, "sort": f.sort, "locked": f.locked, "status": f.status,
    }


def _parse_minmax(data, key):
    v = data.get(key)
    if v in (None, ""):
        return None
    try:
        return Decimal(str(v))
    except (InvalidOperation, ValueError):
        raise BizError(f"{key} 必须是数字")


# ---------------------------------------------------------------- 产品族
@api_view(["GET", "POST"])
def families(request):
    if request.method == "POST":
        require_perm(request.user, "admin:product:edit")
        data = request.data
        if not str(data.get("code", "")).strip() or not str(data.get("name", "")).strip():
            raise BizError("编码和名称必填")
        if ProductFamily.objects.filter(code=data["code"]).exists():
            raise BizError(f"产品族编码 {data['code']} 已存在")
        fam = ProductFamily.objects.create(
            code=data["code"], name=data["name"], remark=data.get("remark", ""),
            sort=int(data.get("sort") or 0),
        )
        audit("family_create", module="product", target_type="family", target_id=fam.id)
        return ok(_fam_dict(fam), message="已创建")

    require_perm(request.user, "qc:doc:view")
    qs = ProductFamily.objects.all()
    kw = request.query_params.get("keyword", "").strip()
    if kw:
        qs = qs.filter(code__icontains=kw) | qs.filter(name__icontains=kw)
    return ok(paginate(qs.order_by("sort", "id"), request, _fam_dict, page_size=100))


@api_view(["GET", "PUT", "DELETE"])
def family_detail(request, pk: int):
    fam = ProductFamily.objects.filter(pk=pk).first()
    if not fam:
        raise BizError("产品族不存在", code=404)
    if request.method == "GET":
        require_perm(request.user, "qc:doc:view")
        return ok(_fam_dict(fam))
    require_perm(request.user, "admin:product:edit")
    if request.method == "PUT":
        data = request.data
        fam.name = data.get("name", fam.name)
        fam.remark = data.get("remark", fam.remark)
        fam.sort = int(data.get("sort") or fam.sort)
        fam.status = data.get("status", fam.status)
        fam.save()
        audit("family_update", module="product", target_type="family", target_id=fam.id)
        return ok(_fam_dict(fam), message="已保存")
    fam.delete()
    audit("family_delete", module="product", target_type="family", target_id=fam.id)
    return ok(message="已删除")


# ---------------------------------------------------------------- 产品配置
@api_view(["GET", "POST"])
def products(request):
    if request.method == "POST":
        require_perm(request.user, "admin:product:edit")
        data = request.data
        fam = ProductFamily.objects.filter(pk=data.get("family_id")).first()
        if not fam:
            raise BizError("请选择产品族")
        code = str(data.get("code", "")).strip()
        if not code or not str(data.get("name", "")).strip():
            raise BizError("编码和名称必填")
        with transaction.atomic():
            exists = Product.objects.select_for_update().filter(code=code, is_current=True).exists()
            if exists:
                raise BizError(f"配置编码 {code} 已存在（编码是规格身份，改规格请用\"发布新版本\"）")
            prod = Product.objects.create(
                code=code, family=fam, name=data["name"],
                spec_json=data.get("spec") or {}, created_by=request.user.id,
            )
        audit("product_create", module="product", target_type="product", target_id=prod.id,
              detail={"code": code})
        return ok(_prod_dict(prod), message="已创建")

    require_perm(request.user, "qc:doc:view")
    qs = Product.objects.select_related("family")
    kw = request.query_params.get("keyword", "").strip()
    if kw:
        qs = qs.filter(code__icontains=kw) | qs.filter(name__icontains=kw)
    if request.query_params.get("family_id"):
        qs = qs.filter(family_id=request.query_params["family_id"])
    if request.query_params.get("all_versions") != "1":
        qs = qs.filter(is_current=True)
    return ok(paginate(qs.order_by("family__sort", "code", "-version"), request, _prod_dict, page_size=100))


@api_view(["GET", "PUT", "DELETE"])
def product_detail(request, pk: int):
    prod = Product.objects.select_related("family").filter(pk=pk).first()
    if not prod:
        raise BizError("产品不存在", code=404)
    if request.method == "GET":
        require_perm(request.user, "qc:doc:view")
        history = [_prod_dict(p, with_family=False) for p in
                   Product.objects.filter(code=prod.code).order_by("-version")]
        return ok({**_prod_dict(prod), "history": history})
    require_perm(request.user, "admin:product:edit")
    if request.method == "PUT":
        if request.data.get("new_version"):
            # 改规格 = 发新版本，旧版本保留
            require_perm(request.user, "admin:product:version")
            spec = request.data.get("spec") or prod.spec_json
            new = Product.publish_new_version(prod, spec, operator_id=request.user.id)
            audit("product_version", module="product", target_type="product", target_id=new.id,
                  detail={"code": new.code, "version": new.version})
            return ok(_prod_dict(new), message=f"已发布 v{new.version}，旧版本保留")
        prod.name = request.data.get("name", prod.name)
        prod.remark = request.data.get("remark", prod.remark)
        prod.status = request.data.get("status", prod.status)
        prod.save()
        return ok(_prod_dict(prod), message="已保存")
    if prod.qc_items.exists():
        raise BizError("该配置已被质检资料引用，不能删除；可改为停用")
    prod.delete()
    audit("product_delete", module="product", target_type="product", target_id=prod.id)
    return ok(message="已删除")


# ---------------------------------------------------------------- 质检字段模板
@api_view(["GET", "PUT"])
def family_fields(request, pk: int):
    fam = ProductFamily.objects.filter(pk=pk).first()
    if not fam:
        raise BizError("产品族不存在", code=404)
    if request.method == "GET":
        require_perm(request.user, "qc:doc:view")
        return ok([_field_dict(f) for f in fam.qc_fields.all()])

    require_perm(request.user, "admin:qcfield:edit")
    rows = request.data.get("fields")
    if rows is None:
        raise BizError("缺少 fields")

    def norm(x):
        try:
            return int(x)
        except (TypeError, ValueError):
            return 0

    with transaction.atomic():
        existing = {f.id: f for f in fam.qc_fields.all()}
        keep_ids = []
        for i, row in enumerate(rows):
            fid = row.get("id")
            code = str(row.get("code", "")).strip()
            if not code:
                raise BizError(f"第 {i + 1} 行字段编码为空")
            defaults = dict(
                fgroup=row.get("fgroup", "item"), code=code,
                label=str(row.get("label", "")).strip() or code,
                ftype=row.get("ftype", "text"), required=bool(row.get("required")),
                unit=row.get("unit", ""), options=row.get("options") or None,
                min_value=_parse_minmax(row, "min_value"), max_value=_parse_minmax(row, "max_value"),
                placeholder=row.get("placeholder", ""), sort=norm(row.get("sort") or i),
                locked=bool(row.get("locked")), status=row.get("status", "enabled"),
            )
            if fid and int(fid) in existing:
                f = existing[int(fid)]
                if f.locked:   # 锁定字段只允许改 label/placeholder/sort
                    f.label, f.placeholder, f.sort = defaults["label"], defaults["placeholder"], defaults["sort"]
                    f.save(update_fields=["label", "placeholder", "sort", "updated_at"])
                else:
                    for k, v in defaults.items():
                        setattr(f, k, v)
                    f.save()
                keep_ids.append(f.id)
            else:
                f = QcField.objects.create(family=fam, **defaults)
                keep_ids.append(f.id)
        deleted = [f.code for f in existing.values() if f.id not in keep_ids and not f.locked]
        if deleted:
            fam.qc_fields.filter(code__in=deleted).delete()
    audit("qcfield_save", module="product", target_type="family", target_id=fam.id,
          detail={"count": len(keep_ids)})
    return ok([_field_dict(f) for f in fam.qc_fields.all()], message="已保存")
