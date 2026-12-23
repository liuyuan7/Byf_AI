"""
核心数据模型：用户、角色、权限、供应商、系统参数、审计日志、通用附件。

设计要点（与需求 V0.10 / 技术 V1.10 对齐）：
1. 手机号即账号，全库唯一，不开放注册；
2. 一个用户可多角色，权限取并集；无角色用户登录后被拦截；
3. 权限三级：模块 module → 页面 page → 按钮 button；
4. 软删除用 deleted_at，不做物理删除（历史单据要能显示"当时是谁"）；
5. token_version 递增即可让旧 token 全部失效。
"""
from django.contrib.auth.base_user import AbstractBaseUser, BaseUserManager
from django.db import models
from django.utils import timezone


class UserType(models.TextChoices):
    INTERNAL = "internal", "内部员工"
    SUPPLIER = "supplier", "供应商"


class UserStatus(models.TextChoices):
    ACTIVE = "active", "正常"
    FROZEN = "frozen", "冻结"
    DISABLED = "disabled", "停用"
    PENDING_ROLE = "pending_role", "待分配角色"


class SysUserManager(BaseUserManager):
    use_in_migrations = True

    def _create(self, mobile, password, **extra):
        if not mobile:
            raise ValueError("手机号不能为空")
        user = self.model(mobile=mobile, **extra)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_user(self, mobile, password=None, **extra):
        return self._create(mobile, password, **extra)

    def create_superuser(self, mobile, password=None, **extra):
        extra.setdefault("user_type", UserType.INTERNAL)
        extra.setdefault("name", mobile)
        return self._create(mobile, password, **extra)


class SysUser(AbstractBaseUser):
    """系统用户。手机号即登录账号。"""

    id = models.BigAutoField(primary_key=True)
    mobile = models.CharField("手机号（登录账号）", max_length=20, unique=True)
    name = models.CharField("姓名", max_length=64)
    english_name = models.CharField("英文名", max_length=64, blank=True, default="")
    user_type = models.CharField("用户类型", max_length=16, choices=UserType.choices, default=UserType.INTERNAL)
    email = models.EmailField("邮箱", blank=True, default="")
    supplier = models.ForeignKey(
        "core.Supplier", null=True, blank=True, on_delete=models.PROTECT,
        related_name="users", verbose_name="所属供应商",
    )
    status = models.CharField("状态", max_length=20, choices=UserStatus.choices, default=UserStatus.PENDING_ROLE)
    must_change_pwd = models.BooleanField("首次登录需改密", default=True)
    token_version = models.IntegerField("令牌版本", default=0)
    fail_count = models.IntegerField("连续登录失败次数", default=0)
    locked_until = models.DateTimeField("锁定至", null=True, blank=True)
    last_login_at = models.DateTimeField("最后登录时间", null=True, blank=True)
    last_login_ip = models.CharField("最后登录 IP", max_length=64, blank=True, default="")
    dingtalk_userid = models.CharField("钉钉 userid", max_length=64, blank=True, default="")
    wechat_openid = models.CharField("微信 openid", max_length=64, blank=True, default="")
    remark = models.CharField("备注", max_length=255, blank=True, default="")
    created_at = models.DateTimeField("创建时间", default=timezone.now)
    updated_at = models.DateTimeField("更新时间", auto_now=True)
    deleted_at = models.DateTimeField("删除时间", null=True, blank=True)

    objects = SysUserManager()

    USERNAME_FIELD = "mobile"
    REQUIRED_FIELDS = ["name"]

    class Meta:
        db_table = "sys_user"
        verbose_name = "用户"
        verbose_name_plural = "用户"
        indexes = [
            models.Index(fields=["user_type", "status"], name="idx_user_type_status"),
            models.Index(fields=["supplier"], name="idx_user_supplier"),
        ]

    def __str__(self):
        return f"{self.name}({self.mobile})"

    # ---- 基础属性 -------------------------------------------------
    @property
    def is_active(self):
        return self.status == UserStatus.ACTIVE and self.deleted_at is None

    @property
    def is_authenticated(self):
        return True

    @property
    def is_anonymous(self):
        return False

    @property
    def is_super_admin(self):
        return self.user_type == UserType.INTERNAL and self.roles.filter(
            code="admin", is_builtin=True
        ).exists()

    # ---- 角色与权限 -----------------------------------------------
    @property
    def roles(self):
        """角色集合（多角色）。用属性而非 M2M，是为了让中间表能带审计字段。"""
        return SysRole.objects.filter(role_users__user_id=self.id)

    def role_codes(self):
        return list(self.roles.values_list("code", flat=True))

    def permission_codes(self):
        """返回该用户全部权限码（多角色并集）。"""
        from apps.core.services import get_user_permissions

        return get_user_permissions(self)

    def has_perm_code(self, code: str) -> bool:
        perms = self.permission_codes()
        if code in perms:
            return True
        # 拥有父级权限即视为拥有其下所有按钮权限（防止漏配）
        parts = code.split(":")
        for i in range(len(parts) - 1, 0, -1):
            if ":".join(parts[:i]) + ":*" in perms:
                return True
        return False


class SysRole(models.Model):
    """角色。内置角色不可删除；自定义角色可增删。"""

    id = models.BigAutoField(primary_key=True)
    code = models.CharField("角色编码", max_length=32, unique=True)
    name = models.CharField("角色名称", max_length=64)
    is_builtin = models.BooleanField("内置角色", default=False)
    status = models.CharField("状态", max_length=16, default="enabled")
    scope = models.CharField("数据范围", max_length=16, default="all",
                             help_text="all=全部；self=本人；supplier=本企业")
    remark = models.CharField("备注", max_length=255, blank=True, default="")
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "sys_role"
        verbose_name = "角色"
        verbose_name_plural = "角色"

    def __str__(self):
        return self.name


class SysUserRole(models.Model):
    id = models.BigAutoField(primary_key=True)
    user = models.ForeignKey(SysUser, on_delete=models.CASCADE, related_name="user_roles")
    role = models.ForeignKey(SysRole, on_delete=models.CASCADE, related_name="role_users")
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "sys_user_role"
        unique_together = [("user", "role")]
        verbose_name = "用户角色"


class PermissionType(models.TextChoices):
    MODULE = "module", "模块"
    PAGE = "page", "页面"
    BUTTON = "button", "按钮"


class SysPermission(models.Model):
    """权限项。code 形如 qc / qc:doc / qc:doc:review。"""

    id = models.BigAutoField(primary_key=True)
    code = models.CharField("权限码", max_length=64, unique=True)
    name = models.CharField("名称", max_length=64)
    ptype = models.CharField("类型", max_length=16, choices=PermissionType.choices)
    parent = models.ForeignKey("self", null=True, blank=True, on_delete=models.CASCADE, related_name="children")
    sort = models.IntegerField("排序", default=0)

    class Meta:
        db_table = "sys_permission"
        verbose_name = "权限项"
        verbose_name_plural = "权限项"
        ordering = ["sort", "id"]

    def __str__(self):
        return f"{self.code} {self.name}"


class SysRolePermission(models.Model):
    id = models.BigAutoField(primary_key=True)
    role = models.ForeignKey(SysRole, on_delete=models.CASCADE, related_name="role_perms")
    permission = models.ForeignKey(SysPermission, on_delete=models.CASCADE, related_name="perm_roles")

    class Meta:
        db_table = "sys_role_permission"
        unique_together = [("role", "permission")]
        verbose_name = "角色权限"


class Supplier(models.Model):
    """供应商档案。账号由公司在后台创建。"""

    id = models.BigAutoField(primary_key=True)
    code = models.CharField("供应商编码", max_length=32, unique=True)
    name = models.CharField("供应商名称", max_length=128)
    short_name = models.CharField("简称", max_length=64, blank=True, default="")
    contact_name = models.CharField("联系人", max_length=64, blank=True, default="")
    contact_mobile = models.CharField("联系电话", max_length=20, blank=True, default="")
    email = models.EmailField("邮箱", blank=True, default="")
    address = models.CharField("地址", max_length=255, blank=True, default="")
    status = models.CharField("状态", max_length=16, default="enabled")
    remark = models.CharField("备注", max_length=255, blank=True, default="")
    created_by = models.BigIntegerField("创建人", null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "sys_supplier"
        verbose_name = "供应商"
        verbose_name_plural = "供应商"
        ordering = ["-id"]

    def __str__(self):
        return self.name


class SysConfig(models.Model):
    """系统参数。密钥类值加密存储，接口只返回掩码。"""

    id = models.BigAutoField(primary_key=True)
    key = models.CharField("参数键", max_length=64, unique=True)
    value = models.TextField("参数值", blank=True, default="")
    grp = models.CharField("分组", max_length=32, default="general")
    value_type = models.CharField("值类型", max_length=16, default="string")
    is_encrypted = models.BooleanField("是否加密存储", default=False)
    editable = models.BooleanField("可在后台修改", default=True)
    remark = models.CharField("说明", max_length=255, blank=True, default="")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "sys_config"
        verbose_name = "系统参数"
        verbose_name_plural = "系统参数"

    def __str__(self):
        return self.key


class SysAuditLog(models.Model):
    """操作审计。登录成功/失败都记，管理员登录单独标记。"""

    id = models.BigAutoField(primary_key=True)
    user_id = models.BigIntegerField("用户 ID", null=True, blank=True)
    account = models.CharField("账号", max_length=64, blank=True, default="")
    module = models.CharField("模块", max_length=32, blank=True, default="")
    action = models.CharField("动作", max_length=64)
    target_type = models.CharField("对象类型", max_length=32, blank=True, default="")
    target_id = models.BigIntegerField("对象 ID", null=True, blank=True)
    detail = models.JSONField("详情", null=True, blank=True)
    ip = models.CharField("IP", max_length=64, blank=True, default="")
    ua = models.CharField("User-Agent", max_length=255, blank=True, default="")
    result = models.CharField("结果", max_length=16, default="success")
    is_admin_entry = models.BooleanField("管理入口登录", default=False)
    created_at = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        db_table = "sys_audit_log"
        verbose_name = "审计日志"
        verbose_name_plural = "审计日志"
        indexes = [models.Index(fields=["module", "action", "created_at"], name="idx_audit_mod_act")]


class Attachment(models.Model):
    """通用附件表。文件存对象存储/磁盘，库里只存元数据（附件与库分离）。"""

    id = models.BigAutoField(primary_key=True)
    biz_type = models.CharField("业务类型", max_length=32, db_index=True)
    biz_id = models.BigIntegerField("业务对象 ID", db_index=True)
    file_name = models.CharField("原始文件名", max_length=255)
    object_key = models.CharField("存储键", max_length=512)
    size = models.BigIntegerField("字节数", default=0)
    mime = models.CharField("类型", max_length=128, blank=True, default="")
    version = models.IntegerField("版本号", default=1)
    uploaded_by = models.BigIntegerField("上传人", null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "sys_attachment"
        verbose_name = "附件"
        verbose_name_plural = "附件"
        indexes = [models.Index(fields=["biz_type", "biz_id"], name="idx_att_biz")]
