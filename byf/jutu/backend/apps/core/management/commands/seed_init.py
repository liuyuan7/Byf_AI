"""
初始化命令：python manage.py seed_init

做四件事（可重复执行，幂等）：
1. 建权限树（模块 → 页面 → 按钮）；
2. 建 7 个内置角色并绑定默认权限；
3. 建管理员账号，以及各角色演示账号；
4. 建演示供应商、产品族、产品配置、质检字段、通知场景与模板。

生产环境第一次部署时执行一次即可；重复执行不会覆盖你改过的模板和密码。
"""
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from apps.core.models import Supplier, SysPermission, SysRole, SysRolePermission, SysUser, SysUserRole, UserStatus
from apps.notify.models import NotifyChannel, NotifyConfig, NotifyReceiver, NotifyScene, NotifyTemplate
from apps.product.models import Product, ProductFamily
from apps.qc.models import QcField, QcFieldGroup, QcFieldType

# ------------------------------------------------------------------ 权限树
# (code, 名称, 类型, 子项)
PERM_TREE = [
    ("qc", "质检管理", "module", [
        ("qc:doc", "质检资料", "page", [
            ("qc:doc:view", "查看", "button", []),
            ("qc:doc:create", "新建", "button", []),
            ("qc:doc:edit", "编辑", "button", []),
            ("qc:doc:delete", "删除", "button", []),
            ("qc:doc:submit", "提交", "button", []),
            ("qc:doc:withdraw", "撤回", "button", []),
        ]),
        ("qc:pool", "任务公共池", "page", [
            ("qc:doc:claim", "领取任务", "button", []),
            ("qc:doc:release", "退回公共池", "button", []),
        ]),
        ("qc:review", "质检审核", "page", [
            ("qc:doc:review", "给出结论", "button", []),
        ]),
    ]),
    ("inq", "询价管理", "module", [
        ("inq:inquiry", "我的询价单", "page", [
            ("inq:inquiry:view", "查看", "button", []),
            ("inq:inquiry:create", "新建", "button", []),
            ("inq:inquiry:edit", "编辑", "button", []),
            ("inq:inquiry:submit", "提交", "button", []),
            ("inq:inquiry:withdraw", "撤回", "button", []),
        ]),
        ("inq:process", "询价单处理", "page", [
            ("inq:process:view", "查看全部", "button", []),
            ("inq:cost:view", "查看成本", "button", []),
            ("inq:cost:create", "提交成本", "button", []),
        ]),
        ("inq:quote", "报价", "page", [
            ("inq:quote:view", "查看报价", "button", []),
            ("inq:quote:create", "提交报价", "button", []),
        ]),
        ("inq:all", "询价总览", "page", [
            ("inq:all:view", "查看全局", "button", []),
        ]),
    ]),
    ("supplier", "供应商管理", "module", [
        ("supplier:view", "供应商档案", "page", [
            ("supplier:view:detail", "查看详情", "button", []),
            ("supplier:create", "新建", "button", []),
            ("supplier:edit", "编辑", "button", []),
        ]),
    ]),
    ("material", "材料价格", "module", [
        ("material:price", "原材料价格", "page", [
            ("material:price:view", "查看", "button", []),
        ]),
    ]),
    ("admin", "管理后台", "module", [
        ("admin:entry", "进入后台", "page", []),
        ("admin:user", "用户管理", "page", [
            ("admin:user:view", "查看", "button", []),
            ("admin:user:create", "新建", "button", []),
            ("admin:user:edit", "编辑", "button", []),
            ("admin:user:resetpwd", "重置密码", "button", []),
            ("admin:user:import", "Excel 导入", "button", []),
        ]),
        ("admin:role", "角色与权限", "page", [
            ("admin:role:view", "查看", "button", []),
            ("admin:role:create", "新建角色", "button", []),
            ("admin:role:edit", "编辑权限", "button", []),
            ("admin:role:delete", "删除角色", "button", []),
        ]),
        ("admin:product", "产品配置", "page", [
            ("admin:product:view", "查看", "button", []),
            ("admin:product:edit", "编辑", "button", []),
            ("admin:product:version", "发布新版本", "button", []),
        ]),
        ("admin:qcfield", "质检字段配置", "page", [
            ("admin:qcfield:view", "查看", "button", []),
            ("admin:qcfield:edit", "编辑", "button", []),
        ]),
        ("admin:config", "系统参数", "page", [
            ("admin:config:view", "查看", "button", []),
            ("admin:config:edit", "编辑", "button", []),
        ]),
        ("admin:notify", "通知设置", "page", [
            ("admin:notify:view", "查看", "button", []),
            ("admin:notify:edit", "编辑", "button", []),
            ("admin:notify:test", "测试发送", "button", []),
        ]),
        ("admin:queue", "发送队列", "page", [
            ("admin:queue:view", "查看", "button", []),
            ("admin:queue:push", "手动推送", "button", []),
            ("admin:queue:retry", "重试", "button", []),
        ]),
        ("admin:audit", "审计日志", "page", [
            ("admin:audit:view", "查看", "button", []),
        ]),
    ]),
]

# ------------------------------------------------------------------ 角色默认权限
ROLE_DEFS = [
    ("supplier", "供应商", "supplier", [
        "qc:doc:view", "qc:doc:create", "qc:doc:edit", "qc:doc:delete",
        "qc:doc:submit", "qc:doc:withdraw",
    ]),
    ("inspector", "质检员", "all", [
        "qc:doc:view", "qc:pool", "qc:doc:claim", "qc:doc:release", "qc:review", "qc:doc:review",
        "material:price:view",
    ]),
    ("sales", "销售", "self", [
        "inq:inquiry", "inq:inquiry:view", "inq:inquiry:create", "inq:inquiry:edit",
        "inq:inquiry:submit", "inq:inquiry:withdraw", "inq:quote", "inq:quote:view",
    ]),
    ("purchaser", "采购员", "all", [
        "inq:process", "inq:process:view", "inq:cost:view", "inq:cost:create",
        "material:price:view",
    ]),
    ("quoter", "报价员", "all", [
        "inq:quote", "inq:quote:view", "inq:quote:create", "inq:cost:view", "inq:process:view",
        "material:price:view",
    ]),
    ("boss", "老板", "all", [
        "qc:doc:view", "inq:process:view", "inq:cost:view", "inq:quote:view", "inq:all", "inq:all:view",
        "supplier", "supplier:view", "supplier:view:detail",
        "material:price:view",
    ]),
    ("admin", "管理员", "all", ["*"]),
]

# ------------------------------------------------------------------ 通知场景
SCENES = [
    ("qc.submitted", "质检资料待领取", "qc", 1, "供应商提交资料后通知质检员"),
    ("qc.claimed", "质检任务已领取", "qc", 2, "有人领取了任务，通知提交人"),
    ("qc.released", "质检任务已释放", "qc", 2, "退回公共池或超时释放"),
    ("qc.passed", "质检通过", "qc", 1, "整单通过，通知提交人"),
    ("qc.rejected", "质检退回", "qc", 1, "有产品被退回，通知提交人"),
    ("inq.submitted", "询价单待处理", "inquiry", 1, "销售提交后通知采购"),
    ("inq.cost_submitted", "成本已提交待报价", "inquiry", 1, "采购提交成本后通知报价员"),
    ("inq.quoted", "报价已完成", "inquiry", 1, "报价员提交后通知销售"),
    ("inq.withdrawn", "询价单已撤回", "inquiry", 2, "任一方撤回"),
    ("task.backlog", "公共池积压提醒", "qc", 3, "积压超过阈值，通知管理者"),
    ("notify_test", "通知渠道测试", "system", 3, "后台测试消息，只发当前管理员"),
]

DEFAULT_TPL = {
    "qc.submitted": ("新资料待领取：合同 {{doc_no}}", "合同号：{{doc_no}}\n供应商：{{supplier_name}}\n产品数：{{item_count}} 个\n\n请到「质检审核队列」领取处理，领取后其他人只能只读查看。"),
    "qc.passed": ("质检通过：合同 {{doc_no}}", "合同号：{{doc_no}}\n结论：全部通过（{{item_count}} 个产品）\n审核人：{{operator}}\n时间：{{time}}\n\n资料已归档，无需再操作。"),
    "qc.rejected": ("合同 {{doc_no}} 有 {{rejected_count}} 个产品被退回", "合同号：{{doc_no}}\n退回产品：{{rejected_products}}\n\n退回原因：{{reason}}\n\n审核人：{{operator}}\n时间：{{time}}\n\n请登录平台，只修改被退回的产品行后重新提交。"),
    "inq.submitted": ("新询价待处理：{{inquiry_no}}", "询价单号：{{inquiry_no}}\n询价单名称：{{inquiry_name}}\n提交人：{{sales_name}}\n附件：{{attach_count}} 个\n\n请到「询价单处理」领取任务并上传处理附件。"),
    "inq.quoted": ("询价 {{inquiry_no}} 已报价", "询价单号：{{inquiry_no}}\n询价单名称：{{inquiry_name}}\n报价版本：v{{version}}\n\n报价已完成，请到「我的询价单」查看报价附件。"),
}


class Command(BaseCommand):
    help = "初始化权限、角色、账号与演示数据（幂等）"

    @transaction.atomic
    def handle(self, *args, **options):
        perms = self._seed_permissions()
        roles = self._seed_roles(perms)
        self._seed_users(roles)
        self._seed_demo_business()
        self._seed_notify()
        self.stdout.write(self.style.SUCCESS("初始化完成"))
        self.stdout.write("  管理员：13800000000 / Admin@123")
        self.stdout.write("  供应商：13900000001 / Supplier@123")
        self.stdout.write("  质检员：13900000002 / Passw0rd123")

    # -------------------------------------------------------------- 权限
    def _seed_permissions(self) -> dict[str, SysPermission]:
        mapping: dict[str, SysPermission] = {}

        def walk(nodes, parent=None, sort_base=0):
            for idx, (code, name, ptype, children) in enumerate(nodes):
                perm, _ = SysPermission.objects.update_or_create(
                    code=code,
                    defaults={"name": name, "ptype": ptype, "parent": parent, "sort": sort_base + idx},
                )
                mapping[code] = perm
                if children:
                    walk(children, perm, 0)

        walk(PERM_TREE)
        return mapping

    # -------------------------------------------------------------- 角色
    def _seed_roles(self, perms) -> dict[str, SysRole]:
        result = {}
        all_codes = list(perms.keys())
        for idx, (code, name, scope, codes) in enumerate(ROLE_DEFS):
            role, created = SysRole.objects.update_or_create(
                code=code,
                defaults={"name": name, "is_builtin": True, "scope": scope,
                          "remark": "系统内置角色，不可删除"},
            )
            result[code] = role
            if created or role.role_perms.count() == 0:
                target = all_codes if codes == ["*"] else codes
                SysRolePermission.objects.bulk_create(
                    [SysRolePermission(role=role, permission=perms[c]) for c in target if c in perms],
                    ignore_conflicts=True,
                )
        return result

    # -------------------------------------------------------------- 账号
    def _seed_users(self, roles: dict[str, SysRole]):
        def ensure(mobile, name, role_codes, user_type="internal", supplier=None, pwd="Passw0rd123"):
            user = SysUser.objects.filter(mobile=mobile).first()
            if not user:
                user = SysUser(mobile=mobile, name=name, user_type=user_type, supplier=supplier)
                user.set_password(pwd)
                user.status = UserStatus.ACTIVE
                user.must_change_pwd = True
                user.save()
            else:
                user.status = UserStatus.ACTIVE
                user.name = user.name or name
                user.save(update_fields=["status", "name"])
            for rc in role_codes:
                role = roles.get(rc)
                if role:
                    SysUserRole.objects.get_or_create(user=user, role=role)
            return user

        admin = ensure("13800000000", "系统管理员", ["admin"], pwd="Admin@123")
        admin.must_change_pwd = False
        admin.save(update_fields=["must_change_pwd"])

        ensure("13900000002", "王芳", ["inspector"])
        ensure("13900000003", "陈静", ["sales"])
        ensure("13900000004", "李强", ["purchaser"])
        ensure("13900000005", "张敏", ["quoter"])
        ensure("13900000006", "刘总", ["boss"])

    # -------------------------------------------------------------- 演示业务数据
    def _seed_demo_business(self):
        supplier, _ = Supplier.objects.get_or_create(
            code="SUP-001",
            defaults={"name": "山东梁山挂车配件厂", "short_name": "梁山配件",
                      "contact_name": "赵经理", "contact_mobile": "13900000001",
                      "address": "山东省济宁市梁山县"},
        )
        user = SysUser.objects.filter(mobile="13900000001").first()
        if not user:
            user = SysUser(mobile="13900000001", name="赵经理", user_type="supplier", supplier=supplier)
            user.set_password("Supplier@123")
            user.status = UserStatus.ACTIVE
            user.save()
        else:
            user.supplier = supplier
            user.save(update_fields=["supplier"])
        role = SysRole.objects.filter(code="supplier").first()
        if role:
            SysUserRole.objects.get_or_create(user=user, role=role)

        families = [
            ("F-TT", "蹄铁", [("hardness", "硬度", QcFieldType.NUMBER, "HRC", True, 40, 60),
                             ("size_len", "长度", QcFieldType.NUMBER, "mm", True, 180, 260),
                             ("appearance", "外观检查", QcFieldType.TEXT, "", False, None, None)]),
            ("F-TLZ", "凸轮轴", [("material", "材质", QcFieldType.SELECT, "", True, None, None),
                               ("length", "总长", QcFieldType.NUMBER, "mm", True, 1000, 2000),
                               ("runout", "径向跳动", QcFieldType.NUMBER, "mm", True, 0, 0.5)]),
        ]
        for fcode, fname, fields in families:
            fam, _ = ProductFamily.objects.get_or_create(code=fcode, defaults={"name": fname})
            for idx, (code, label, ftype, unit, required, mn, mx) in enumerate(fields, start=1):
                QcField.objects.get_or_create(
                    family=fam, code=code,
                    defaults={"label": label, "ftype": ftype, "unit": unit, "required": required,
                              "min_value": mn, "max_value": mx, "sort": idx,
                              "fgroup": QcFieldGroup.ITEM,
                              "options": ["QT450-10", "QT500-7", "45#钢"] if ftype == QcFieldType.SELECT else None},
                )
            # 单据级与通用字段
            for idx, (code, label, ftype, group, locked) in enumerate([
                ("contract_no", "合同号", QcFieldType.TEXT, QcFieldGroup.DOC, True),
                ("inspect_date", "检测日期", QcFieldType.DATE, QcFieldGroup.COMMON, False),
                ("inspect_org", "检测机构", QcFieldType.TEXT, QcFieldGroup.COMMON, False),
            ], start=100):
                QcField.objects.get_or_create(
                    family=fam, code=code,
                    defaults={"label": label, "ftype": ftype, "fgroup": group,
                              "required": code == "contract_no", "locked": locked, "sort": idx},
                )

        Product.objects.get_or_create(
            code="CP-001-W220", version=1,
            defaults={"family": ProductFamily.objects.get(code="F-TT"), "name": "蹄铁 · 加宽 220mm",
                      "spec_json": {"长度": "220mm", "材质": "QT450-10", "表面": "喷漆"},
                      "is_current": True},
        )
        Product.objects.get_or_create(
            code="CP-002-L1600", version=1,
            defaults={"family": ProductFamily.objects.get(code="F-TLZ"), "name": "凸轮轴 · 1600mm",
                      "spec_json": {"总长": "1600mm", "材质": "45#钢"}, "is_current": True},
        )

    # -------------------------------------------------------------- 通知
    def _seed_notify(self):
        for code, name, module, priority, desc in SCENES:
            NotifyScene.objects.update_or_create(
                code=code, defaults={"name": name, "module": module, "priority": priority,
                                     "description": desc, "enabled": True},
            )
            # 站内信强制开启，不可关闭
            channels = ["inbox"] if code == "notify_test" else ["inbox", "dingtalk_app"]
            NotifyConfig.objects.get_or_create(scene_code=code, defaults={"channels": channels})
            for channel in channels:
                if NotifyTemplate.objects.filter(scene_code=code, channel=channel).exists():
                    continue
                title, body = DEFAULT_TPL.get(code, (name, "{{content}}"))
                NotifyTemplate.objects.create(
                    scene_code=code, channel=channel, version=1, is_current=True,
                    title_tpl=title, body_tpl=body,
                )

        for code, name, role_code in [
            ("qc.submitted", "质检资料待领取", "inspector"),
            ("qc.passed", "质检通过", "supplier"),
            ("qc.rejected", "质检退回", "supplier"),
            ("inq.submitted", "询价单待处理", "purchaser"),
            ("inq.cost_submitted", "成本已提交待报价", "quoter"),
            ("inq.quoted", "报价已完成", "sales"),
            ("task.backlog", "公共池积压提醒", "boss"),
        ]:
            role = SysRole.objects.filter(code=role_code).first()
            if role and not NotifyReceiver.objects.filter(scene_code=code).exists():
                NotifyReceiver.objects.create(
                    scene_code=code, receiver_type="role", role=role,
                )

        NotifyChannel.objects.get_or_create(
            code="inbox", defaults={"name": "站内信", "enabled": True},
        )
        NotifyChannel.objects.get_or_create(
            code="dingtalk_app", defaults={"name": "钉钉应用消息", "enabled": False},
        )
