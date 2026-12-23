"""
询价链路：销售提交 → 采购核算成本 → 报价员出报价 → 销售拿结果。

三条设计原则：
1. 销售接口层拿不到成本字段和成本附件 —— 不是前端隐藏，是后端不返回；
2. 采购与报价都是"多版本"，每次提交生成新版本，旧版本永久保留；
3. 采购/报价都走公共池领取，同一单同一时刻只有一个人能处理。
"""
from django.db import models
from django.utils import timezone


class InquiryStatus(models.TextChoices):
    DRAFT = "draft", "草稿"
    SUBMITTED = "submitted", "待采购领取"
    COSTING = "costing", "采购处理中"
    QUOTING = "quoting", "待报价"
    QUOTED = "quoted", "已报价"
    CLOSED = "closed", "已关闭"
    WITHDRAWN = "withdrawn", "已撤回"


class Inquiry(models.Model):
    id = models.BigAutoField(primary_key=True)
    inquiry_no = models.CharField("询价单号", max_length=64, unique=True)
    inquiry_name = models.CharField("询价单名称", max_length=128)
    sales = models.ForeignKey("core.SysUser", on_delete=models.PROTECT, related_name="inquiries")
    remark = models.CharField("备注", max_length=1000, blank=True, default="")
    status = models.CharField("状态", max_length=20, choices=InquiryStatus.choices, default=InquiryStatus.DRAFT)
    submitted_at = models.DateTimeField("提交时间", null=True, blank=True)
    # 采购领取
    claimed_by = models.ForeignKey("core.SysUser", null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name="inq_claimed", verbose_name="采购领取人")
    claimed_at = models.DateTimeField("采购领取时间", null=True, blank=True)
    timeout_at = models.DateTimeField("采购超时时间", null=True, blank=True)
    # 报价人（报价员可不走领取池，直接处理待报价单）
    quoter = models.ForeignKey("core.SysUser", null=True, blank=True, on_delete=models.SET_NULL,
                               related_name="inq_quoted")
    quoted_at = models.DateTimeField("报价时间", null=True, blank=True)
    cost_version_no = models.IntegerField("最新成本版本", default=0)
    quote_version_no = models.IntegerField("最新报价版本", default=0)
    closed_at = models.DateTimeField("关闭时间", null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)
    deleted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "inq_inquiry"
        verbose_name = "询价单"
        verbose_name_plural = "询价单"
        indexes = [
            models.Index(fields=["status", "submitted_at"], name="idx_inq_status_sub"),
            models.Index(fields=["sales", "created_at"], name="idx_inq_sales"),
            models.Index(fields=["claimed_by", "status"], name="idx_inq_claimed"),
        ]

    def __str__(self):
        return self.inquiry_no


class VersionStatus(models.TextChoices):
    DRAFT = "draft", "草稿"
    SUBMITTED = "submitted", "已提交"
    SUPERSEDED = "superseded", "已被新版本取代"


class InquiryCostVersion(models.Model):
    """采购成本版本。金额字段可选：有的公司只放附件，不想在系统留数字。"""

    id = models.BigAutoField(primary_key=True)
    inquiry = models.ForeignKey(Inquiry, on_delete=models.CASCADE, related_name="cost_versions")
    version_no = models.IntegerField("版本号", default=1)
    is_current = models.BooleanField("当前版本", default=True)
    cost_amount = models.DecimalField("成本合计", max_digits=14, decimal_places=2, null=True, blank=True)
    currency = models.CharField("币种", max_length=8, default="CNY")
    remark = models.CharField("说明", max_length=1000, blank=True, default="")
    status = models.CharField("版本状态", max_length=16, choices=VersionStatus.choices,
                              default=VersionStatus.DRAFT)
    created_by = models.ForeignKey("core.SysUser", null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name="cost_versions")
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "inq_cost_version"
        verbose_name = "成本版本"
        verbose_name_plural = "成本版本"
        unique_together = [("inquiry", "version_no")]
        ordering = ["-version_no"]


class InquiryQuoteVersion(models.Model):
    """对外报价版本。销售只看得到这张表。"""

    id = models.BigAutoField(primary_key=True)
    inquiry = models.ForeignKey(Inquiry, on_delete=models.CASCADE, related_name="quote_versions")
    version_no = models.IntegerField("版本号", default=1)
    is_current = models.BooleanField("当前版本", default=True)
    quote_amount = models.DecimalField("报价合计", max_digits=14, decimal_places=2, null=True, blank=True)
    currency = models.CharField("币种", max_length=8, default="USD")
    remark = models.CharField("说明", max_length=1000, blank=True, default="")
    status = models.CharField("版本状态", max_length=16, choices=VersionStatus.choices,
                              default=VersionStatus.DRAFT)
    created_by = models.ForeignKey("core.SysUser", null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name="quote_versions")
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "inq_quote_version"
        verbose_name = "报价版本"
        verbose_name_plural = "报价版本"
        unique_together = [("inquiry", "version_no")]
        ordering = ["-version_no"]
