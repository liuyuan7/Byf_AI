"""
通知模块数据模型。

核心结构：sys_message 一张表同时承担三件事
  ① 站内信副本（channel=inbox，永久保留，是"当时通知里写了什么"的唯一凭证）
  ② 钉钉发送队列（channel=dingtalk_app，send_status 表达排队/发送/失败/超额）
  ③ 全渠道发送台账（谁、什么时候、发没发、失败原因）

配额：sys_notify_quota 按 (月份, 渠道) 记账，钉钉应用消息默认每月 10000 条。
"""
from django.db import models
from django.utils import timezone

CHANNEL_INBOX = "inbox"
CHANNEL_DINGTALK_APP = "dingtalk_app"
CHANNEL_DINGTALK_ROBOT = "dingtalk_robot"
CHANNEL_WECHAT_MP = "wechat_mp"

CHANNEL_CHOICES = [
    (CHANNEL_INBOX, "站内信"),
    (CHANNEL_DINGTALK_APP, "钉钉应用消息"),
    (CHANNEL_DINGTALK_ROBOT, "钉钉群机器人"),
    (CHANNEL_WECHAT_MP, "微信公众号"),
]


class SendStatus(models.TextChoices):
    QUEUED = "queued", "排队中"
    SENDING = "sending", "发送中"
    SENT = "sent", "已发送"
    FAILED = "failed", "发送失败"
    BLOCKED = "blocked", "超额待推送"
    FALLBACK = "fallback", "钉钉未送达（站内信已发）"
    CANCELED = "canceled", "已取消"


class NotifyScene(models.Model):
    """通知场景目录。priority 越小越优先：1 业务流转 2 一般提醒 3 统计播报。"""

    id = models.BigAutoField(primary_key=True)
    code = models.CharField("场景码", max_length=48, unique=True)
    name = models.CharField("场景名称", max_length=64)
    module = models.CharField("所属模块", max_length=16, default="system")
    priority = models.IntegerField("优先级", default=2)
    description = models.CharField("说明", max_length=255, blank=True, default="")
    enabled = models.BooleanField("启用", default=True)

    class Meta:
        db_table = "notify_scene"
        verbose_name = "通知场景"
        verbose_name_plural = "通知场景"
        ordering = ["priority", "code"]

    def __str__(self):
        return f"{self.code} {self.name}"


class NotifyChannel(models.Model):
    """渠道配置（全局一套）。Secret 加密存储，接口只返回掩码。"""

    id = models.BigAutoField(primary_key=True)
    code = models.CharField("渠道码", max_length=24, unique=True, choices=CHANNEL_CHOICES)
    name = models.CharField("渠道名称", max_length=32)
    enabled = models.BooleanField("启用", default=False)
    client_id = models.CharField("ClientID / AppID", max_length=128, blank=True, default="")
    client_secret_enc = models.TextField("Secret（加密）", blank=True, default="")
    agent_id = models.CharField("AgentId", max_length=64, blank=True, default="")
    extra = models.JSONField("其他配置", default=dict, blank=True)
    last_test_at = models.DateTimeField("最近测试时间", null=True, blank=True)
    last_test_ok = models.BooleanField("最近测试是否成功", default=False)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "notify_channel"
        verbose_name = "通知渠道"
        verbose_name_plural = "通知渠道"

    def __str__(self):
        return self.name


class NotifyConfig(models.Model):
    """场景开关。站内信固定开启，channels 必须含 inbox（服务层强制校验）。"""

    id = models.BigAutoField(primary_key=True)
    scene_code = models.CharField("场景码", max_length=48, unique=True)
    channels = models.JSONField("启用渠道", default=list)
    quiet_hours = models.BooleanField("遵守免打扰时段", default=True)
    enabled = models.BooleanField("启用", default=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "notify_config"
        verbose_name = "通知场景开关"
        verbose_name_plural = "通知场景开关"


class ReceiverType(models.TextChoices):
    ROLE = "role", "按角色"
    USER = "user", "指定人员"
    RELATION = "relation", "单据关系人"


class NotifyReceiver(models.Model):
    """节点接收人配置：按角色 / 指定人 / 单据关系人。"""

    id = models.BigAutoField(primary_key=True)
    scene_code = models.CharField("场景码", max_length=48, db_index=True)
    receiver_type = models.CharField("类型", max_length=16, choices=ReceiverType.choices)
    role = models.ForeignKey("core.SysRole", null=True, blank=True, on_delete=models.CASCADE)
    user = models.ForeignKey("core.SysUser", null=True, blank=True, on_delete=models.CASCADE)
    relation = models.CharField("关系字段", max_length=32, blank=True, default="",
                                help_text="如 submitter / claimed_by / sales / supplier")
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "notify_receiver"
        verbose_name = "节点接收人"
        verbose_name_plural = "节点接收人"


class NotifyTemplate(models.Model):
    """消息模板（场景 × 渠道 × 版本）。占位符 {{var}} 走白名单校验。"""

    id = models.BigAutoField(primary_key=True)
    scene_code = models.CharField("场景码", max_length=48, db_index=True)
    channel = models.CharField("渠道", max_length=24, choices=CHANNEL_CHOICES)
    version = models.IntegerField("版本", default=1)
    is_current = models.BooleanField("当前版本", default=True)
    title_tpl = models.CharField("标题模板", max_length=255)
    body_tpl = models.TextField("正文模板")
    updated_by = models.BigIntegerField("修改人", null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "notify_template"
        verbose_name = "消息模板"
        verbose_name_plural = "消息模板"
        unique_together = [("scene_code", "channel", "version")]


class SysMessage(models.Model):
    """站内信 + 发送队列 + 发送台账（三合一）。"""

    id = models.BigAutoField(primary_key=True)
    receiver_id = models.BigIntegerField("接收人", db_index=True)
    receiver_type = models.CharField("接收人类型", max_length=16, default="internal")
    scene_code = models.CharField("场景码", max_length=48, db_index=True)
    channel = models.CharField("渠道", max_length=24, choices=CHANNEL_CHOICES)
    title = models.CharField("标题", max_length=128)
    content = models.TextField("正文")
    ref_type = models.CharField("关联单据类型", max_length=32, blank=True, default="")
    ref_id = models.BigIntegerField("关联单据 ID", null=True, blank=True)
    ref_no = models.CharField("关联单号", max_length=64, blank=True, default="",
                              help_text="合同号 / 询价单号，便于按单号反查")
    send_status = models.CharField("发送状态", max_length=16, choices=SendStatus.choices,
                                   default=SendStatus.QUEUED)
    priority = models.IntegerField("优先级", default=2)
    retry_count = models.IntegerField("重试次数", default=0)
    error_msg = models.CharField("失败原因", max_length=512, blank=True, default="")
    external_msg_id = models.CharField("钉钉 task_id / 微信 msgid", max_length=128, blank=True, default="")
    quota_period = models.CharField("配额月份", max_length=7, blank=True, default="")
    is_manual = models.BooleanField("手动推送", default=False)
    manual_by = models.BigIntegerField("手动推送操作人", null=True, blank=True)
    dedup_key = models.CharField("幂等键", max_length=191, unique=True, null=True, blank=True)
    queued_at = models.DateTimeField("入队时间", default=timezone.now)
    next_attempt_at = models.DateTimeField("下次重试时间", null=True, blank=True)
    sent_at = models.DateTimeField("送达时间", null=True, blank=True)
    read_at = models.DateTimeField("站内信已读时间", null=True, blank=True)
    created_at = models.DateTimeField("创建时间", default=timezone.now)

    class Meta:
        db_table = "sys_message"
        verbose_name = "消息"
        verbose_name_plural = "消息"
        indexes = [
            models.Index(fields=["receiver_id", "read_at", "created_at"], name="idx_msg_receiver"),
            models.Index(fields=["send_status", "priority", "queued_at"], name="idx_msg_queue"),
            models.Index(fields=["channel", "send_status", "quota_period"], name="idx_msg_quota"),
            models.Index(fields=["ref_no"], name="idx_msg_refno"),
            models.Index(fields=["dedup_key"], name="idx_msg_dedup"),
        ]

    def __str__(self):
        return f"{self.channel}:{self.title}"


class NotifyQuota(models.Model):
    """月度配额账本。sent_count 是唯一统计口径（只有钉钉发送成功才自增）。"""

    id = models.BigAutoField(primary_key=True)
    period = models.CharField("月份", max_length=7)  # 2026-11
    channel = models.CharField("渠道", max_length=24, choices=CHANNEL_CHOICES)
    sent_count = models.IntegerField("已发送", default=0)
    limit_count = models.IntegerField("上限", default=10000)
    blocked_count = models.IntegerField("被拦条数", default=0)
    manual_count = models.IntegerField("手动放行条数", default=0)
    failed_count = models.IntegerField("失败条数", default=0)
    alerted_80 = models.BooleanField("已发 80% 预警", default=False)
    alerted_100 = models.BooleanField("已发 100% 预警", default=False)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "notify_quota"
        verbose_name = "通知配额"
        verbose_name_plural = "通知配额"
        unique_together = [("period", "channel")]
