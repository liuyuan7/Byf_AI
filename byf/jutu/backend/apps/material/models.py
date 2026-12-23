"""材料价格数据域：全平台共用一份行情价、报价单材料价、成交价与运费线路。

设计要点：
1. 牌号字典覆盖钢材/铝材/铜材，常用牌号置顶；
2. 行情价每次录入存一条、不覆盖，靠 quote_date 留历史出走势；
3. 报价单材料价必须人工核准（approved）后才进入核算与走势；
4. 运费线路存预估价，实际运费留在成交/核算时手填。
"""
from django.db import models
from django.utils import timezone


class MaterialGrade(models.Model):
    """材料牌号字典。"""
    id = models.BigAutoField(primary_key=True)
    name = models.CharField("牌号", max_length=64, unique=True)
    category = models.CharField("材料大类", max_length=32)
    standard = models.CharField("执行标准", max_length=64, blank=True, default="")
    common_spec = models.CharField("常用规格", max_length=64, blank=True, default="")
    is_common = models.BooleanField("常用牌号", default=False)
    status = models.CharField("状态", max_length=16, default="enabled")
    sort = models.IntegerField("排序", default=0)

    class Meta:
        db_table = "mat_grade"
        verbose_name = "材料牌号"
        verbose_name_plural = "材料牌号"
        ordering = ["sort", "id"]

    def __str__(self):
        return f"{self.name}({self.category})"


class DataKind(models.TextChoices):
    REAL = "实价", "实价（公开挂牌）"
    REF = "参照", "参照（同类折算）"
    BASE = "基准", "基准（原料价）"


class MarketPrice(models.Model):
    """行情价。每次报价存一条，不覆盖，形成历史。"""
    id = models.BigAutoField(primary_key=True)
    grade = models.ForeignKey(MaterialGrade, on_delete=models.PROTECT, related_name="prices", verbose_name="牌号")
    region = models.CharField("一级地区", max_length=64)
    market = models.CharField("二级市场/仓库", max_length=64, blank=True, default="")
    mill = models.CharField("钢厂", max_length=64, blank=True, default="")
    spec = models.CharField("规格", max_length=64, blank=True, default="")
    process = models.CharField("工艺", max_length=32, blank=True, default="")
    basis = models.CharField("价格基准", max_length=32, default="仓库自提")
    price = models.DecimalField("含税价（元/吨）", max_digits=14, decimal_places=2)
    data_kind = models.CharField("数据性质", max_length=16, choices=DataKind.choices, default=DataKind.REAL)
    source_note = models.CharField("来源备注", max_length=255, blank=True, default="")
    quote_date = models.DateField("报价日期")
    created_by = models.ForeignKey("core.SysUser", null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name="mat_prices", verbose_name="录入人")
    created_at = models.DateTimeField("录入时间", default=timezone.now)

    class Meta:
        db_table = "mat_market_price"
        verbose_name = "行情价"
        verbose_name_plural = "行情价"
        ordering = ["-quote_date", "-id"]
        indexes = [
            models.Index(fields=["grade", "quote_date"], name="idx_mat_price_grade_date"),
            models.Index(fields=["region"], name="idx_mat_price_region"),
        ]


class QuoteStatus(models.TextChoices):
    PENDING = "pending", "待核准"
    APPROVED = "approved", "已核准"
    REJECTED = "rejected", "已驳回"


class QuoteMaterialPrice(models.Model):
    """报价单里的材料基准价，需人工核准后才生效。"""
    id = models.BigAutoField(primary_key=True)
    grade = models.ForeignKey(MaterialGrade, on_delete=models.PROTECT, related_name="quote_prices", verbose_name="牌号")
    quote_no = models.CharField("报价单号/询价单号", max_length=64)
    region = models.CharField("地区", max_length=64, blank=True, default="")
    spec = models.CharField("规格", max_length=64, blank=True, default="")
    price = models.DecimalField("材料价（元/吨）", max_digits=14, decimal_places=2)
    quote_date = models.DateField("报价日期")
    note = models.CharField("备注", max_length=255, blank=True, default="")
    status = models.CharField("核准状态", max_length=16, choices=QuoteStatus.choices, default=QuoteStatus.PENDING)
    reviewed_by = models.ForeignKey("core.SysUser", null=True, blank=True, on_delete=models.SET_NULL,
                                    related_name="mat_quote_reviews", verbose_name="核准人")
    reviewed_at = models.DateTimeField("核准时间", null=True, blank=True)
    created_by = models.ForeignKey("core.SysUser", null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name="mat_quote_prices", verbose_name="登记人")
    created_at = models.DateTimeField("登记时间", default=timezone.now)

    class Meta:
        db_table = "mat_quote_price"
        verbose_name = "报价单材料价"
        verbose_name_plural = "报价单材料价"
        ordering = ["-quote_date", "-id"]
        indexes = [models.Index(fields=["status", "quote_date"], name="idx_mat_quote_status")]


class ActualDeal(models.Model):
    """实际采购成交价，沉淀公司自己的真实成交数据。"""
    id = models.BigAutoField(primary_key=True)
    grade = models.ForeignKey(MaterialGrade, on_delete=models.PROTECT, related_name="deals", verbose_name="牌号")
    region = models.CharField("地区", max_length=64, blank=True, default="")
    spec = models.CharField("规格", max_length=64, blank=True, default="")
    deal_price = models.DecimalField("成交价（元/吨）", max_digits=14, decimal_places=2)
    freight_paid = models.DecimalField("实际运费（元/吨，手填）", max_digits=14, decimal_places=2,
                                       null=True, blank=True)
    quantity = models.DecimalField("采购数量（吨）", max_digits=14, decimal_places=3, null=True, blank=True)
    deal_date = models.DateField("采购日期")
    note = models.CharField("备注（供应商/单号）", max_length=255, blank=True, default="")
    created_by = models.ForeignKey("core.SysUser", null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name="mat_deals", verbose_name="登记人")
    created_at = models.DateTimeField("登记时间", default=timezone.now)

    class Meta:
        db_table = "mat_actual_deal"
        verbose_name = "实际成交价"
        verbose_name_plural = "实际成交价"
        ordering = ["-deal_date", "-id"]
        indexes = [models.Index(fields=["grade", "deal_date"], name="idx_mat_deal_grade_date")]


class FreightRoute(models.Model):
    """运费线路预估价（外部无可靠接口，自行维护）。"""
    id = models.BigAutoField(primary_key=True)
    origin = models.CharField("出发地", max_length=64)
    destination = models.CharField("目的地", max_length=64)
    distance_km = models.IntegerField("里程（km）", null=True, blank=True)
    transport_type = models.CharField("运输方式", max_length=16, default="整车")
    estimated_price = models.DecimalField("预估运费（元/吨）", max_digits=14, decimal_places=2)
    min_tonnage = models.DecimalField("起运吨数", max_digits=14, decimal_places=3, null=True, blank=True)
    valid_from = models.DateField("生效日期", null=True, blank=True)
    created_by = models.ForeignKey("core.SysUser", null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name="mat_routes", verbose_name="维护人")
    created_at = models.DateTimeField("维护时间", default=timezone.now)

    class Meta:
        db_table = "mat_freight_route"
        verbose_name = "运费线路"
        verbose_name_plural = "运费线路"
        ordering = ["id"]


# ---------------------------------------------------------------- 自动同步预留（可插拔行情数据源）
class SyncProvider(models.TextChoices):
    MANUAL = "manual", "手工录入 / 公开数据（当前）"
    EXCEL = "excel", "服务器 Excel 定时入库"
    MYSTEEL_MDS = "mysteel_mds", "Mysteel MDS 付费接口"
    MYSTEEL_AI = "mysteel_ai", "Mysteel AI 生产力平台 Key"
    NBS = "nbs", "国家统计局免费基准 API"


class PriceSyncConfig(models.Model):
    """行情价自动同步配置。凭证只放服务器 .env，本表不存任何密钥。"""
    id = models.BigAutoField(primary_key=True)
    provider = models.CharField("数据源", max_length=32, choices=SyncProvider.choices,
                                default=SyncProvider.MANUAL)
    enabled = models.BooleanField("启用自动同步", default=False)
    cron_note = models.CharField("同步频率说明", max_length=64, default="每日 08:30")
    excel_dir = models.CharField("Excel 扫描目录", max_length=255, blank=True, default="")
    last_run_at = models.DateTimeField("上次同步时间", null=True, blank=True)
    last_status = models.CharField("上次同步状态", max_length=16, default="never")
    last_message = models.TextField("上次同步说明", blank=True, default="")
    updated_by = models.ForeignKey("core.SysUser", null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name="mat_sync_configs", verbose_name="修改人")
    updated_at = models.DateTimeField("修改时间", default=timezone.now)

    class Meta:
        db_table = "mat_price_sync_config"
        verbose_name = "行情同步配置"
        verbose_name_plural = "行情同步配置"


class PriceGradeMapping(models.Model):
    """内部牌号 → 外部数据源指标编码映射。

    后续开通 Mysteel 后，只需在此填入各牌号对应的指标编码，
    无需改表结构、无需改前端。
    """
    id = models.BigAutoField(primary_key=True)
    grade = models.OneToOneField(MaterialGrade, on_delete=models.CASCADE,
                                 related_name="ext_mapping", verbose_name="内部牌号")
    provider = models.CharField("适用数据源", max_length=32, default=SyncProvider.MYSTEEL_MDS)
    external_code = models.CharField("外部指标编码", max_length=128, blank=True, default="")
    external_name = models.CharField("外部指标名称", max_length=128, blank=True, default="")
    default_region = models.CharField("默认地区", max_length=64, blank=True, default="")
    default_spec = models.CharField("默认规格", max_length=64, blank=True, default="")
    enabled = models.BooleanField("参与同步", default=True)
    updated_at = models.DateTimeField("更新时间", default=timezone.now)

    class Meta:
        db_table = "mat_grade_mapping"
        verbose_name = "牌号映射"
        verbose_name_plural = "牌号映射"
        ordering = ["grade__sort", "grade__id"]


class PriceSyncLog(models.Model):
    """每次同步的运行记录：成功/跳过/失败原因都留痕。"""
    id = models.BigAutoField(primary_key=True)
    provider = models.CharField("数据源", max_length=32)
    started_at = models.DateTimeField("开始时间", default=timezone.now)
    finished_at = models.DateTimeField("结束时间", null=True, blank=True)
    status = models.CharField("状态", max_length=16, default="running")
    fetched = models.IntegerField("拉取条数", default=0)
    created = models.IntegerField("新增条数", default=0)
    skipped = models.IntegerField("跳过条数", default=0)
    message = models.TextField("说明/失败原因", blank=True, default="")
    triggered_by = models.ForeignKey("core.SysUser", null=True, blank=True, on_delete=models.SET_NULL,
                                     related_name="mat_sync_logs", verbose_name="触发人")

    class Meta:
        db_table = "mat_price_sync_log"
        verbose_name = "行情同步日志"
        verbose_name_plural = "行情同步日志"
        ordering = ["-started_at", "-id"]
