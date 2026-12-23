"""
质检模块数据模型。

结构：合同（QcDoc，单据头）→ 产品行（QcDocItem，明细）→ 每行按批次出结论。

三条硬约束：
1. 合同号全系统唯一 —— 一份合同只有一个"资料身份"；
2. 一个合同可含多个产品、每个产品可含多个批次，唯一键 (doc, product, batch_no)；
3. 结论按产品行给，支持"部分退回"：通过的行走 passed，退回的行写原因，互不影响。
"""
from django.db import models
from django.utils import timezone


class QcDocStatus(models.TextChoices):
    DRAFT = "draft", "草稿"
    SUBMITTED = "submitted", "待领取"
    REVIEWING = "reviewing", "审核中"
    PARTIAL_PASSED = "partial_passed", "部分通过"
    PASSED = "passed", "已通过"
    REJECTED = "rejected", "已退回"
    WITHDRAWN = "withdrawn", "已撤回"


class ItemResult(models.TextChoices):
    PENDING = "pending", "待审"
    PASSED = "passed", "通过"
    REJECTED = "rejected", "退回"


class QcFieldGroup(models.TextChoices):
    DOC = "doc", "单据级"
    ITEM = "item", "检测项"
    COMMON = "common", "通用"


class QcFieldType(models.TextChoices):
    TEXT = "text", "单行文本"
    TEXTAREA = "textarea", "多行文本"
    NUMBER = "number", "数值"
    DATE = "date", "日期"
    SELECT = "select", "单选"
    MULTI = "multi", "多选"
    BOOL = "bool", "是/否"


class QcField(models.Model):
    """质检字段模板，挂在产品族上。同一族下所有配置共用这套字段。"""

    id = models.BigAutoField(primary_key=True)
    family = models.ForeignKey("product.ProductFamily", on_delete=models.CASCADE, related_name="qc_fields")
    fgroup = models.CharField("分组", max_length=16, choices=QcFieldGroup.choices, default=QcFieldGroup.ITEM)
    code = models.CharField("字段编码", max_length=48)
    label = models.CharField("字段名称", max_length=64)
    ftype = models.CharField("字段类型", max_length=16, choices=QcFieldType.choices, default=QcFieldType.TEXT)
    required = models.BooleanField("必填", default=False)
    unit = models.CharField("单位", max_length=16, blank=True, default="")
    options = models.JSONField("选项", null=True, blank=True)
    min_value = models.DecimalField("最小值", max_digits=14, decimal_places=4, null=True, blank=True)
    max_value = models.DecimalField("最大值", max_digits=14, decimal_places=4, null=True, blank=True)
    placeholder = models.CharField("提示文字", max_length=128, blank=True, default="")
    sort = models.IntegerField("排序", default=0)
    locked = models.BooleanField("锁定不可删", default=False, help_text="单据级系统字段如合同号")
    status = models.CharField("状态", max_length=16, default="enabled")
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "qc_field"
        verbose_name = "质检字段"
        verbose_name_plural = "质检字段"
        unique_together = [("family", "code")]
        ordering = ["family", "fgroup", "sort", "id"]


class QcDoc(models.Model):
    """质检资料（单据头，一份合同一条）。"""

    id = models.BigAutoField(primary_key=True)
    doc_no = models.CharField("合同号", max_length=64, unique=True)
    supplier = models.ForeignKey("core.Supplier", on_delete=models.PROTECT, related_name="qc_docs")
    submitter = models.ForeignKey("core.SysUser", on_delete=models.PROTECT, related_name="qc_submitted")
    doc_values = models.JSONField("单据级字段值", default=dict, blank=True)
    status = models.CharField("状态", max_length=20, choices=QcDocStatus.choices, default=QcDocStatus.DRAFT)
    remark = models.CharField("备注", max_length=500, blank=True, default="")
    submitted_at = models.DateTimeField("提交时间", null=True, blank=True)
    # 任务领取（公共池）
    claimed_by = models.ForeignKey("core.SysUser", null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name="qc_claimed")
    claimed_at = models.DateTimeField("领取时间", null=True, blank=True)
    timeout_at = models.DateTimeField("超时时间", null=True, blank=True)
    reviewer = models.ForeignKey("core.SysUser", null=True, blank=True, on_delete=models.SET_NULL,
                                 related_name="qc_reviewed", verbose_name="审核人")
    reviewed_at = models.DateTimeField("审核完成时间", null=True, blank=True)
    total_items = models.IntegerField("产品行数", default=0)
    passed_items = models.IntegerField("通过行数", default=0)
    rejected_items = models.IntegerField("退回行数", default=0)
    last_action_at = models.DateTimeField("最后操作时间", null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)
    deleted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "qc_doc"
        verbose_name = "质检资料"
        verbose_name_plural = "质检资料"
        indexes = [
            models.Index(fields=["status", "submitted_at"], name="idx_qc_status_sub"),
            models.Index(fields=["supplier", "created_at"], name="idx_qc_supplier"),
            models.Index(fields=["claimed_by", "status"], name="idx_qc_claimed"),
        ]

    def __str__(self):
        return self.doc_no

    def recalc(self):
        """按明细行重算汇总与状态。所有结论变更后都必须调它，避免计数漂移。"""
        items = list(self.items.all())
        total = len(items)
        passed = sum(1 for i in items if i.result == ItemResult.PASSED)
        rejected = sum(1 for i in items if i.result == ItemResult.REJECTED)
        pending = total - passed - rejected
        self.total_items, self.passed_items, self.rejected_items = total, passed, rejected
        if self.status in (QcDocStatus.REVIEWING, QcDocStatus.SUBMITTED) and pending == 0:
            if rejected == 0:
                self.status = QcDocStatus.PASSED
            elif passed == 0:
                self.status = QcDocStatus.REJECTED
            else:
                self.status = QcDocStatus.PARTIAL_PASSED
            self.reviewed_at = timezone.now()
        self.save(update_fields=["total_items", "passed_items", "rejected_items",
                                 "status", "reviewed_at", "updated_at"])


class QcDocItem(models.Model):
    """产品行。一个合同下每个"产品 × 批次"一行。"""

    id = models.BigAutoField(primary_key=True)
    doc = models.ForeignKey(QcDoc, on_delete=models.CASCADE, related_name="items")
    seq = models.IntegerField("行号", default=1)
    product = models.ForeignKey("product.Product", on_delete=models.PROTECT, related_name="qc_items")
    product_code = models.CharField("配置编码", max_length=64)
    product_name = models.CharField("产品名称", max_length=128)
    family_name = models.CharField("产品族", max_length=64, blank=True, default="")
    spec_snapshot = models.JSONField("规格快照", default=dict, blank=True)
    batch_no = models.CharField("批次号", max_length=32)
    field_values = models.JSONField("检测项值", default=dict, blank=True)
    result = models.CharField("结论", max_length=16, choices=ItemResult.choices, default=ItemResult.PENDING)
    reject_reason = models.CharField("退回原因", max_length=500, blank=True, default="")
    reviewed_by = models.ForeignKey("core.SysUser", null=True, blank=True, on_delete=models.SET_NULL,
                                    related_name="qc_item_reviewed")
    reviewed_at = models.DateTimeField("结论时间", null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "qc_doc_item"
        verbose_name = "质检产品行"
        verbose_name_plural = "质检产品行"
        unique_together = [("doc", "product", "batch_no")]
        ordering = ["doc", "seq"]
        indexes = [models.Index(fields=["doc", "result"], name="idx_qcitem_doc_result")]


class QcReviewLog(models.Model):
    """审核留痕：谁在什么时候对哪一行做了什么。不可删。"""

    id = models.BigAutoField(primary_key=True)
    doc = models.ForeignKey(QcDoc, on_delete=models.CASCADE, related_name="logs")
    item = models.ForeignKey(QcDocItem, null=True, blank=True, on_delete=models.SET_NULL, related_name="logs")
    action = models.CharField("动作", max_length=32)
    result = models.CharField("结论", max_length=16, blank=True, default="")
    reason = models.CharField("原因/备注", max_length=500, blank=True, default="")
    operator = models.ForeignKey("core.SysUser", null=True, blank=True, on_delete=models.SET_NULL)
    operator_name = models.CharField("操作人姓名", max_length=64, blank=True, default="")
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "qc_review_log"
        verbose_name = "质检审核留痕"
        verbose_name_plural = "质检审核留痕"
        ordering = ["-id"]
