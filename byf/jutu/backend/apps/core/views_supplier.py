"""供应商档案与审计日志查询。"""
from django.db.models import Q
from rest_framework.decorators import api_view

from apps.core.exceptions import BizError, ok
from apps.core.models import Supplier, SysAuditLog, SysUser
from apps.core.permissions import require_perm
from apps.core.services import audit, paginate


def _supplier_dict(sp: Supplier) -> dict:
    return {
        "id": sp.id,
        "code": sp.code,
        "name": sp.name,
        "short_name": sp.short_name,
        "contact_name": sp.contact_name,
        "contact_mobile": sp.contact_mobile,
        "email": sp.email,
        "address": sp.address,
        "status": sp.status,
        "remark": sp.remark,
        "account_count": SysUser.objects.filter(supplier=sp, deleted_at__isnull=True).count(),
        "created_at": sp.created_at.isoformat() if sp.created_at else None,
    }


@api_view(["GET"])
def supplier_list(request):
    require_perm(request.user, "supplier:view")
    qs = Supplier.objects.all().order_by("-id")
    if keyword := request.query_params.get("keyword", "").strip():
        qs = qs.filter(Q(name__icontains=keyword) | Q(code__icontains=keyword)
                       | Q(contact_name__icontains=keyword))
    if status := request.query_params.get("status"):
        qs = qs.filter(status=status)
    return ok(paginate(qs, request, _supplier_dict))


@api_view(["POST"])
def supplier_create(request):
    require_perm(request.user, "supplier:create")
    code = str(request.data.get("code", "")).strip()
    name = str(request.data.get("name", "")).strip()
    if not code or not name:
        raise BizError("供应商编码和名称必填")
    if Supplier.objects.filter(code=code).exists():
        raise BizError(f"供应商编码 {code} 已存在")
    sp = Supplier.objects.create(
        code=code, name=name,
        short_name=str(request.data.get("short_name", "")).strip(),
        contact_name=str(request.data.get("contact_name", "")).strip(),
        contact_mobile=str(request.data.get("contact_mobile", "")).strip(),
        email=str(request.data.get("email", "")).strip(),
        address=str(request.data.get("address", "")).strip(),
        remark=str(request.data.get("remark", "")).strip(),
        created_by=request.user.id,
    )
    audit("supplier_create", module="supplier", target_type="sys_supplier", target_id=sp.id,
          detail={"code": code, "name": name})
    return ok(_supplier_dict(sp), message="供应商已创建")


@api_view(["GET", "PUT"])
def supplier_detail(request, pk: int):
    sp = Supplier.objects.filter(pk=pk).first()
    if not sp:
        raise BizError("供应商不存在", code=404)
    if request.method == "GET":
        require_perm(request.user, "supplier:view:detail")
        data = _supplier_dict(sp)
        data["accounts"] = [
            {"id": u.id, "name": u.name, "mobile": u.mobile, "status": u.status}
            for u in SysUser.objects.filter(supplier=sp, deleted_at__isnull=True)
        ]
        return ok(data)

    require_perm(request.user, "supplier:edit")
    for field in ("name", "short_name", "contact_name", "contact_mobile", "email", "address", "remark", "status"):
        if field in request.data:
            setattr(sp, field, str(request.data[field]).strip())
    sp.save()
    audit("supplier_update", module="supplier", target_type="sys_supplier", target_id=sp.id)
    return ok(_supplier_dict(sp), message="已保存")


@api_view(["GET"])
def audit_list(request):
    require_perm(request.user, "admin:audit:view")
    qs = SysAuditLog.objects.all().order_by("-id")
    if module := request.query_params.get("module"):
        qs = qs.filter(module=module)
    if action := request.query_params.get("action"):
        qs = qs.filter(action=action)
    if account := request.query_params.get("account", "").strip():
        qs = qs.filter(account__icontains=account)
    if result := request.query_params.get("result"):
        qs = qs.filter(result=result)
    if start := request.query_params.get("start"):
        qs = qs.filter(created_at__date__gte=start)
    if end := request.query_params.get("end"):
        qs = qs.filter(created_at__date__lte=end)

    def dump(row: SysAuditLog) -> dict:
        return {
            "id": row.id,
            "account": row.account,
            "module": row.module,
            "action": row.action,
            "target_type": row.target_type,
            "target_id": row.target_id,
            "detail": row.detail,
            "ip": row.ip,
            "result": row.result,
            "is_admin_entry": row.is_admin_entry,
            "created_at": row.created_at.isoformat() if row.created_at else None,
        }

    return ok(paginate(qs, request, dump, page_size=50))
