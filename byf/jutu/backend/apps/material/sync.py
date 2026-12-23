"""行情价统一同步入库器。

所有数据源产出标准 PriceTick 后，由此处统一处理：
- 牌号名匹配内部字典（未匹配记入跳过原因）
- 按 (牌号+地区+市场+钢厂+规格+报价日期) 幂等去重，不覆盖已有历史价
- 写审计日志与同步运行日志

恒定安全：manual 模式空跑，不产生任何外部请求或写入。
"""
from __future__ import annotations

import datetime as dt

from django.db import transaction
from django.utils import timezone

from apps.core.services import audit
from apps.material.models import (MaterialGrade, MarketPrice, PriceGradeMapping,
                                  PriceSyncConfig, PriceSyncLog, SyncProvider)
from apps.material.providers import PriceTick, get_provider


def get_or_create_config() -> PriceSyncConfig:
    cfg, _ = PriceSyncConfig.objects.get_or_create(
        pk=1,
        defaults={
            "provider": SyncProvider.MANUAL,
            "enabled": False,
            "cron_note": "每日 08:30",
        },
    )
    return cfg


def ensure_mappings() -> int:
    """为尚无映射的牌号补一条空映射记录，方便后续一次性填外部指标编码。"""
    existing = set(PriceGradeMapping.objects.values_list("grade_id", flat=True))
    missing = [MaterialGrade(pk=gid) for gid in
               MaterialGrade.objects.exclude(pk__in=existing).values_list("pk", flat=True)]
    if missing:
        PriceGradeMapping.objects.bulk_create(
            [PriceGradeMapping(grade=g, provider=get_or_create_config().provider) for g in missing],
            ignore_conflicts=True,
        )
    return PriceGradeMapping.objects.count()


def run_sync(*, provider_key: str | None = None, triggered_by=None, dry_run: bool = False) -> PriceSyncLog:
    """执行一次同步，返回运行日志对象。不抛异常（失败原因写入日志）。"""
    cfg = get_or_create_config()
    key = provider_key or cfg.provider
    provider = get_provider(key)
    log = PriceSyncLog.objects.create(provider=key, status="running", triggered_by=triggered_by)

    try:
        if not cfg.enabled and not provider_key and not dry_run:
            if key == SyncProvider.MANUAL:
                log.status = "skipped"
                log.message = "当前为手工模式，未启用自动同步；公开数据继续手工登记/导入"
                log.finished_at = timezone.now()
                log.save(update_fields=["status", "message", "finished_at"])
                return log
            raise RuntimeError("自动同步未启用（可在材料价格页开启，或显式手动触发）")
        mappings = list(PriceGradeMapping.objects.filter(enabled=True).select_related("grade"))
        ticks: list[PriceTick] = provider.fetch(mappings)
        grade_map = {g.name.strip(): g for g in MaterialGrade.objects.filter(status="enabled")}

        created = 0
        skipped = 0
        with transaction.atomic():
            for t in ticks:
                g = grade_map.get(t.grade_name.strip())
                if not g:
                    skipped += 1
                    continue
                dup = MarketPrice.objects.filter(
                    grade=g, region=t.region, market=t.market, mill=t.mill,
                    spec=t.spec, quote_date=t.quote_date,
                ).exists()
                if dup:
                    skipped += 1
                    continue
                if not dry_run:
                    MarketPrice.objects.create(
                        grade=g, region=t.region or "全国", market=t.market, mill=t.mill,
                        spec=t.spec, process=t.process, basis=t.basis,
                        price=t.price, data_kind=t.data_kind,
                        source_note=t.source_note, quote_date=t.quote_date,
                        created_by=None,
                    )
                    audit("material.price.sync", module="material", target_type="market_price",
                          detail={"grade": g.name, "price": float(t.price),
                                  "date": t.quote_date.isoformat(), "provider": key},
                          user=triggered_by)
                created += 1

        log.fetched = len(ticks)
        log.created = created
        log.skipped = skipped
        log.status = "success"
        log.message = (f"试运行：可新增 {created} 条，跳过 {skipped} 条" if dry_run else
                       f"同步完成：新增 {created} 条，跳过重复/无效 {skipped} 条")
    except Exception as exc:
        log.status = "failed"
        log.message = str(exc)[:1000]

    log.finished_at = timezone.now()
    log.save(update_fields=["fetched", "created", "skipped", "status", "message", "finished_at"])

    if not dry_run:
        cfg.last_run_at = log.finished_at
        cfg.last_status = log.status
        cfg.last_message = log.message
        cfg.save(update_fields=["last_run_at", "last_status", "last_message"])
    return log


def log_dict(log: PriceSyncLog) -> dict:
    return {
        "id": log.id, "provider": log.provider,
        "started_at": log.started_at.strftime("%Y-%m-%d %H:%M:%S") if log.started_at else "",
        "status": log.status, "fetched": log.fetched, "created": log.created,
        "skipped": log.skipped, "message": log.message,
        "by": log.triggered_by.name if log.triggered_by else "系统定时",
    }
