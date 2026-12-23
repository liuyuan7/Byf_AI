"""行情数据源管理接口：查看/切换数据源、维护牌号映射、手动触发同步、查看日志。

读权限沿用 material:price:view；写操作仅限管理员角色。
"""
from __future__ import annotations

from django.utils import timezone
from rest_framework.decorators import api_view

from apps.core.exceptions import BizError, ok
from apps.core.models import SysUserRole
from apps.core.permissions import require_perm
from apps.core.services import audit
from apps.material.models import (PriceGradeMapping, PriceSyncConfig, PriceSyncLog,
                                  SyncProvider)
from apps.material.providers import list_providers
from apps.material.sync import ensure_mappings, get_or_create_config, log_dict, run_sync

PERM = "material:price:view"


def _require_admin(user):
    if not SysUserRole.objects.filter(user=user, role__code="admin").exists():
        raise BizError("只有管理员可以修改行情数据源配置", code=403)


def _mapping_dict(m: PriceGradeMapping) -> dict:
    return {
        "id": m.id, "grade_id": m.grade_id, "grade_name": m.grade.name,
        "category": m.grade.category, "provider": m.provider,
        "external_code": m.external_code, "external_name": m.external_name,
        "default_region": m.default_region, "default_spec": m.default_spec,
        "enabled": m.enabled,
    }


@api_view(["GET", "PUT"])
def sync_config(request):
    """GET 查看当前数据源/适配器/运行状态；PUT 切换数据源或启停自动同步。"""
    require_perm(request.user, PERM)
    cfg = get_or_create_config()

    if request.method == "PUT":
        _require_admin(request.user)
        b = request.data if isinstance(request.data, dict) else {}
        if "provider" in b:
            if b["provider"] not in SyncProvider.values:
                raise BizError("数据源类型不正确")
            cfg.provider = b["provider"]
        if "enabled" in b:
            cfg.enabled = bool(b["enabled"])
        if "cron_note" in b:
            cfg.cron_note = str(b["cron_note"])[:64]
        if "excel_dir" in b:
            cfg.excel_dir = str(b["excel_dir"])[:255]
        cfg.updated_by = request.user
        cfg.updated_at = timezone.now()
        cfg.save()
        if cfg.provider != SyncProvider.MANUAL:
            ensure_mappings()
        audit("material.sync.config", module="material", target_type="price_sync_config",
              target_id=cfg.id, detail={"provider": cfg.provider, "enabled": cfg.enabled},
              user=request.user)
        return ok({"provider": cfg.provider, "enabled": cfg.enabled}, message="数据源配置已保存")

    total = ensure_mappings()
    mapped = PriceGradeMapping.objects.filter(enabled=True).exclude(external_code="").count()
    recent = PriceSyncLog.objects.all()[:10]
    return ok({
        "provider": cfg.provider,
        "enabled": cfg.enabled,
        "cron_note": cfg.cron_note,
        "excel_dir": cfg.excel_dir,
        "last_run_at": cfg.last_run_at.strftime("%Y-%m-%d %H:%M:%S") if cfg.last_run_at else "",
        "last_status": cfg.last_status,
        "last_message": cfg.last_message,
        "providers": list_providers(),
        "mapping_total": total,
        "mapping_filled": mapped,
        "logs": [log_dict(l) for l in recent],
    })


@api_view(["POST"])
def sync_run(request):
    """手动触发一次同步（管理员）；试运行模式不写库。"""
    require_perm(request.user, PERM)
    _require_admin(request.user)
    b = request.data if isinstance(request.data, dict) else {}
    dry_run = bool(b.get("dry_run"))
    provider_key = b.get("provider") or None
    if provider_key and provider_key not in SyncProvider.values:
        raise BizError("数据源类型不正确")
    log = run_sync(provider_key=provider_key, triggered_by=request.user, dry_run=dry_run)
    if log.status == "failed":
        raise BizError(f"同步失败：{log.message}")
    return ok(log_dict(log), message=log.message)


@api_view(["GET"])
def sync_logs(request):
    require_perm(request.user, PERM)
    return ok([log_dict(l) for l in PriceSyncLog.objects.all()[:30]])


@api_view(["GET", "PUT"])
def sync_mapping(request):
    """查询或批量维护牌号 → 外部指标编码映射。"""
    require_perm(request.user, PERM)
    if request.method == "GET":
        ensure_mappings()
        return ok([_mapping_dict(m) for m in
                   PriceGradeMapping.objects.select_related("grade").all()])
    _require_admin(request.user)
    b = request.data if isinstance(request.data, dict) else {}
    rows = b.get("rows")
    if not isinstance(rows, list):
        raise BizError("格式不对，缺少 rows")
    updated = 0
    for row in rows:
        mid = row.get("id")
        m = PriceGradeMapping.objects.filter(pk=mid).first()
        if not m:
            continue
        if "external_code" in row:
            m.external_code = str(row["external_code"] or "").strip()[:128]
        if "external_name" in row:
            m.external_name = str(row["external_name"] or "").strip()[:128]
        if "default_region" in row:
            m.default_region = str(row["default_region"] or "").strip()[:64]
        if "default_spec" in row:
            m.default_spec = str(row["default_spec"] or "").strip()[:64]
        if "enabled" in row:
            m.enabled = bool(row["enabled"])
        m.updated_at = timezone.now()
        m.save()
        updated += 1
    audit("material.sync.mapping", module="material", target_type="price_grade_mapping",
          detail={"updated": updated}, user=request.user)
    return ok({"updated": updated}, message=f"已更新 {updated} 条映射")
