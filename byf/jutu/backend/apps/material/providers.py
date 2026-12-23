"""材料行情数据源适配器框架（可插拔）。

设计目的
--------
现阶段使用合法公开数据（手工登记 / 导入 JSON），后续开通 Mysteel 付费接口时，
只需选择对应 provider 并在服务器 .env 填凭证，不需改数据库、接口或前端。

统一契约
--------
任何数据源实现 BasePriceProvider.fetch(mappings)，返回 list[PriceTick]。
入库、去重、审计、日志由 apps.material.sync 统一处理，provider 不直接写库。

后续接入 Mysteel MDS 的具体步骤
--------------------------------
1. 在 .env 填 MYSTEEL_MDS_API_URL / MYSTEEL_MDS_APP_KEY / MYSTEEL_MDS_SECRET
2. 在「材料价格 → 牌号映射」中填入各牌号对应的钢联指标编码
3. 后台「自动同步」切换数据源为 mysteel_mds 并启用（或设 MAT_PRICE_PROVIDER）
4. 按客户经理交付的接口文档，仅需调整 MysteelMDSProvider 的
   _build_payload() 和 _parse_response() 两个方法（其余代码全复用）
"""
from __future__ import annotations

import csv
import datetime as dt
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from pathlib import Path

import requests
from django.conf import settings

from apps.material.models import DataKind, SyncProvider


class ProviderNotConfigured(RuntimeError):
    """数据源凭证或映射未配置，明确提示而非静默失败。"""


@dataclass
class PriceTick:
    """一条标准行情价记录（所有数据源统一输出这个结构）。"""
    grade_name: str
    region: str
    price: Decimal
    quote_date: dt.date
    market: str = ""
    mill: str = ""
    spec: str = ""
    process: str = ""
    basis: str = "仓库自提"
    data_kind: str = DataKind.REAL
    source_note: str = ""
    external_code: str = ""

    def dedup_key(self) -> tuple:
        """去重键：同牌号+地区+市场+钢厂+规格+报价日期视为同一条，不重复入库。"""
        return (self.grade_name.strip(), self.region.strip(), self.market.strip(),
                self.mill.strip(), self.spec.strip(), self.quote_date.isoformat())


def _dec(value) -> Decimal | None:
    if value is None or str(value).strip() == "":
        return None
    try:
        num = Decimal(str(value).strip().replace(",", ""))
    except (InvalidOperation, ValueError):
        return None
    return num if num >= 0 else None


def _date(value) -> dt.date | None:
    if value is None or str(value).strip() == "":
        return None
    s = str(value).strip()[:10].replace("/", "-")
    for fmt in ("%Y-%m-%d", "%Y%m%d"):
        try:
            return dt.datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    return None


class BasePriceProvider:
    """所有行情数据源的基类。"""
    key: str = ""
    label: str = ""
    requires_credentials: bool = False
    env_hint: str = ""

    @property
    def configured(self) -> bool:
        if not self.requires_credentials:
            return True
        return self._check_credentials()

    def _check_credentials(self) -> bool:
        return True

    def fetch(self, mappings) -> list[PriceTick]:
        raise NotImplementedError

    def status_hint(self) -> str:
        if self.configured:
            return "已就绪"
        return f"待配置：{self.env_hint}"


class ManualProvider(BasePriceProvider):
    """当前阶段：公开数据由采购手工登记或导入 JSON，不自动拉取。"""
    key = SyncProvider.MANUAL
    label = "手工录入 / 公开数据（当前）"

    def fetch(self, mappings) -> list[PriceTick]:
        return []

    def status_hint(self) -> str:
        return "当前使用合法公开数据，手工登记或导入 JSON；无需外部凭证"


class ExcelProvider(BasePriceProvider):
    """定时读取服务器上合法导出的行情 Excel / CSV（零成本路径）。

    表头支持中英文别名：牌号/grade、地区/region、价格/price、日期/date 等。
    文件放在 MAT_EXCEL_DIR 目录，按修改时间取最新一份。
    """
    key = SyncProvider.EXCEL
    label = "服务器 Excel 定时入库"
    env_hint = "MAT_EXCEL_DIR（服务器目录）"

    def _check_credentials(self) -> bool:
        return bool(getattr(settings, "MAT_EXCEL_DIR", ""))

    @property
    def configured(self) -> bool:
        return self._check_credentials()

    def status_hint(self) -> str:
        d = getattr(settings, "MAT_EXCEL_DIR", "")
        if not d:
            return "待配置 MAT_EXCEL_DIR"
        return f"扫描目录：{d}" if Path(d).exists() else f"目录不存在：{d}"

    def fetch(self, mappings) -> list[PriceTick]:
        directory = getattr(settings, "MAT_EXCEL_DIR", "")
        if not directory or not Path(directory).is_dir():
            raise ProviderNotConfigured(f"Excel 目录未配置或不存在：{directory or '(空)'}")
        files = [p for p in Path(directory).iterdir()
                 if p.is_file() and p.suffix.lower() in (".xlsx", ".xls", ".csv")]
        if not files:
            return []
        target = max(files, key=lambda p: p.stat().st_mtime)
        rows = self._read_rows(target)
        ticks: list[PriceTick] = []
        for row in rows:
            g = str(row.get("grade") or row.get("牌号") or "").strip()
            price = _dec(row.get("price") or row.get("价格") or row.get("含税价"))
            date = _date(row.get("date") or row.get("报价日期") or row.get("日期"))
            region = str(row.get("region") or row.get("地区") or "").strip()
            if not g or price is None or date is None:
                continue
            ticks.append(PriceTick(
                grade_name=g, region=region or "全国",
                price=price, quote_date=date,
                market=str(row.get("market") or row.get("市场") or "").strip(),
                mill=str(row.get("mill") or row.get("钢厂") or "").strip(),
                spec=str(row.get("spec") or row.get("规格") or "").strip(),
                source_note=f"Excel导入:{target.name}",
            ))
        return ticks

    @staticmethod
    def _read_rows(path: Path) -> list[dict]:
        if path.suffix.lower() == ".csv":
            with path.open("r", encoding="utf-8-sig", newline="") as f:
                return list(csv.DictReader(f))
        from openpyxl import load_workbook
        wb = load_workbook(path, read_only=True, data_only=True)
        ws = wb.active
        it = ws.iter_rows(values_only=True)
        headers = [str(h or "").strip() for h in next(it, ())]
        result = []
        for values in it:
            if not any(v is not None for v in values):
                continue
            result.append({h: v for h, v in zip(headers, values) if h})
        wb.close()
        return result


class MysteelMDSProvider(BasePriceProvider):
    """Mysteel MDS 数据对接服务（付费签约后启用）。

    签约后由客户经理提供接口地址、密钥、指标编码与返回样例。
    届时只需按实际文档微调 _build_payload / _parse_response，其余流程全复用。
    """
    key = SyncProvider.MYSTEEL_MDS
    label = "Mysteel MDS 付费接口"
    requires_credentials = True
    env_hint = "MYSTEEL_MDS_API_URL / MYSTEEL_MDS_APP_KEY / MYSTEEL_MDS_SECRET"

    def _check_credentials(self) -> bool:
        return all([getattr(settings, "MYSTEEL_MDS_API_URL", ""),
                    getattr(settings, "MYSTEEL_MDS_APP_KEY", ""),
                    getattr(settings, "MYSTEEL_MDS_SECRET", "")])

    def _build_payload(self, mappings) -> dict:
        # 按实际接口文档调整请求体结构
        return {
            "indicators": [m.external_code for m in mappings if m.external_code],
            "date": dt.date.today().isoformat(),
        }

    def _parse_response(self, body: dict, mapping_by_code: dict) -> list[PriceTick]:
        # 兼容常见返回形态：{"data": [...]} / {"rows": [...]} / 直接 list
        raw = ((body.get("data") or body.get("rows") or body.get("result") or [])
               if isinstance(body, dict) else body)
        ticks: list[PriceTick] = []
        for item in raw or []:
            if not isinstance(item, dict):
                continue
            code = str(item.get("code") or item.get("indicatorCode") or item.get("指标编码") or "")
            m = mapping_by_code.get(code)
            grade_name = (m.grade.name if m else None) or item.get("grade") or item.get("gradeName") or item.get("牌号")
            price = _dec(item.get("price") or item.get("value") or item.get("价格"))
            date = _date(item.get("date") or item.get("quoteDate") or item.get("日期")) or dt.date.today()
            if not grade_name or price is None:
                continue
            ticks.append(PriceTick(
                grade_name=str(grade_name).strip(),
                region=str(item.get("region") or (m.default_region if m else "") or "全国").strip(),
                price=price, quote_date=date,
                market=str(item.get("market") or "").strip(),
                mill=str(item.get("mill") or "").strip(),
                spec=str(item.get("spec") or (m.default_spec if m else "") or "").strip(),
                source_note="Mysteel MDS",
                external_code=code,
            ))
        return ticks

    def fetch(self, mappings) -> list[PriceTick]:
        if not self.configured:
            raise ProviderNotConfigured("Mysteel MDS 凭证未配置，请在 .env 填写 " + self.env_hint)
        usable = [m for m in mappings if m.external_code]
        if not usable:
            raise ProviderNotConfigured("尚未维护牌号映射，请先在「材料价格 → 牌号映射」填入 Mysteel 指标编码")
        resp = requests.post(
            settings.MYSTEEL_MDS_API_URL,
            json=self._build_payload(usable),
            headers={
                "Authorization": f"Bearer {settings.MYSTEEL_MDS_APP_KEY}",
                "X-Secret": settings.MYSTEEL_MDS_SECRET,
                "Content-Type": "application/json",
            },
            timeout=30,
        )
        resp.raise_for_status()
        return self._parse_response(resp.json(), {m.external_code: m for m in usable})


class MysteelAIProvider(BasePriceProvider):
    """Mysteel AI 生产力平台 / Skills 开放平台 Key（预留）。

    该通道为 MCP / 自然语言问数形态，具体批量取数接口以官方开放文档为准。
    """
    key = SyncProvider.MYSTEEL_AI
    label = "Mysteel AI 生产力平台 Key"
    requires_credentials = True
    env_hint = "MYSTEEL_AI_API_KEY（ai.mysteel.com 个人中心生成）"

    def _check_credentials(self) -> bool:
        return bool(getattr(settings, "MYSTEEL_AI_API_KEY", ""))

    def fetch(self, mappings) -> list[PriceTick]:
        if not self.configured:
            raise ProviderNotConfigured("Mysteel AI Key 未配置，请在 .env 填写 " + self.env_hint)
        raise ProviderNotConfigured(
            "Mysteel AI 平台为 MCP/问数形态，需按官方接口文档补充批量取数实现；"
            "如需稳定定时入库，建议使用 Mysteel MDS 数据对接服务"
        )


class NBSProvider(BasePriceProvider):
    """国家统计局免费基准 API（预留，仅少数大宗基准覆盖）。"""
    key = SyncProvider.NBS
    label = "国家统计局免费基准 API"
    requires_credentials = False

    def fetch(self, mappings) -> list[PriceTick]:
        raise ProviderNotConfigured(
            "统计局公开接口仅覆盖少数基准品种（如 20# 无缝管、螺纹钢、电解铜、A00 铝等），"
            "需按实际返回指标编码补充解析后再启用"
        )


PROVIDERS: dict[str, BasePriceProvider] = {
    p.key: p for p in (
        ManualProvider(), ExcelProvider(), MysteelMDSProvider(),
        MysteelAIProvider(), NBSProvider(),
    )
}


def get_provider(key: str) -> BasePriceProvider:
    return PROVIDERS.get(key, PROVIDERS[SyncProvider.MANUAL])


def list_providers() -> list[dict]:
    return [
        {"key": p.key, "label": p.label, "configured": p.configured, "hint": p.status_hint()}
        for p in PROVIDERS.values()
    ]
