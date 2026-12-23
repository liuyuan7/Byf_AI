"""
产品两级结构：产品族 → 产品配置。

为什么分两级：
- 质检字段是"这一类产品该验什么"，同一个族下所有规格共用一套，所以字段挂产品族；
- 但实际验收必须精确到规格（1600mm 和 1800mm 的检测值不能混），所以要有唯一配置编码。

编码与版本：
- code 是"配置线"的身份（如 CP-001-L16-HD），同一 code 可以有多条 version 记录；
- 只有 is_current=True 的那条能被选用于新单据；
- 改规格 = 在原 code 上发新 version；长期并行供货 = 新建 code。
"""
from django.db import models, transaction
from django.utils import timezone


class ProductFamily(models.Model):
    id = models.BigAutoField(primary_key=True)
    code = models.CharField("产品族编码", max_length=32, unique=True)
    name = models.CharField("产品族名称", max_length=64)
    remark = models.CharField("备注", max_length=255, blank=True, default="")
    sort = models.IntegerField("排序", default=0)
    status = models.CharField("状态", max_length=16, default="enabled")
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "sys_product_family"
        verbose_name = "产品族"
        verbose_name_plural = "产品族"
        ordering = ["sort", "id"]

    def __str__(self):
        return self.name


class Product(models.Model):
    id = models.BigAutoField(primary_key=True)
    code = models.CharField("配置编码", max_length=64, db_index=True)
    family = models.ForeignKey(ProductFamily, on_delete=models.PROTECT, related_name="products",
                               verbose_name="产品族")
    name = models.CharField("产品名称", max_length=128)
    spec_json = models.JSONField("规格参数", default=dict, blank=True)
    version = models.IntegerField("版本号", default=1)
    is_current = models.BooleanField("当前版本", default=True)
    status = models.CharField("状态", max_length=16, default="enabled")
    remark = models.CharField("备注", max_length=255, blank=True, default="")
    created_by = models.BigIntegerField("创建人", null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "sys_product"
        verbose_name = "产品配置"
        verbose_name_plural = "产品配置"
        unique_together = [("code", "version")]
        indexes = [
            models.Index(fields=["family", "is_current"], name="idx_prod_family_current"),
            models.Index(fields=["code", "is_current"], name="idx_prod_code_current"),
        ]

    def __str__(self):
        return f"{self.code} v{self.version}"

    @classmethod
    def publish_new_version(cls, base: "Product", spec_json: dict, operator_id=None) -> "Product":
        """在原编码上发布新版本：旧版本置 is_current=False，全程同一事务。"""
        with transaction.atomic():
            Product.objects.select_for_update().filter(code=base.code, is_current=True).update(is_current=False)
            max_ver = Product.objects.filter(code=base.code).aggregate(m=models.Max("version"))["m"] or 0
            return cls.objects.create(
                code=base.code, family=base.family, name=base.name,
                spec_json=spec_json, version=max_ver + 1, is_current=True,
                created_by=operator_id,
            )
