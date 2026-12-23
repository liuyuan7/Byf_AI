"""用户 / 角色 / 权限 / 导入 的接口测试。"""
import io

from django.core.cache import cache
from django.test import TestCase
from openpyxl import Workbook
from rest_framework.test import APIClient

from apps.core.models import SysPermission, SysRole, SysRolePermission, SysUser, SysUserRole, UserStatus


class AdminApiTest(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()
        self.p_admin = SysPermission.objects.create(code="admin", name="管理后台", ptype="module")
        for code, name, ptype in [
            ("admin:entry", "进入后台", "page"),
            ("admin:user", "用户管理", "page"),
            ("admin:user:view", "查看用户", "button"),
            ("admin:user:create", "新建用户", "button"),
            ("admin:user:edit", "编辑用户", "button"),
            ("admin:user:resetpwd", "重置密码", "button"),
            ("admin:user:import", "导入", "button"),
            ("admin:role", "角色", "page"),
            ("admin:role:view", "查看角色", "button"),
            ("admin:role:create", "新建角色", "button"),
            ("admin:role:edit", "配置权限", "button"),
            ("admin:role:delete", "删除角色", "button"),
            ("supplier:view", "供应商", "page"),
            ("supplier:create", "新建供应商", "button"),
        ]:
            SysPermission.objects.create(code=code, name=name, ptype=ptype, parent=self.p_admin)

        self.role_admin = SysRole.objects.create(code="admin", name="管理员", is_builtin=True)
        SysRolePermission.objects.bulk_create([
            SysRolePermission(role=self.role_admin, permission=p) for p in SysPermission.objects.all()
        ])
        self.admin = SysUser.objects.create(mobile="13800000000", name="管理员", status=UserStatus.ACTIVE)
        self.admin.set_password("Admin@123")
        self.admin.save()
        SysUserRole.objects.create(user=self.admin, role=self.role_admin)

        # 一个没有管理权限的普通角色
        self.role_sales = SysRole.objects.create(code="sales", name="销售", is_builtin=True)
        perm = SysPermission.objects.create(code="qc:doc:view", name="查看质检", ptype="button")
        SysRolePermission.objects.create(role=self.role_sales, permission=perm)
        self.sales = SysUser.objects.create(mobile="13900000003", name="销售", status=UserStatus.ACTIVE)
        self.sales.set_password("Sales@123")
        self.sales.save()
        SysUserRole.objects.create(user=self.sales, role=self.role_sales)

        self._login(self.admin.mobile, "Admin@123")

    def _login(self, mobile, pwd):
        resp = self.client.post("/api/auth/login", {"mobile": mobile, "password": pwd}, format="json")
        token = resp.json()["data"]["access_token"]
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
        return resp

    # ---------------------------------------------------------- 用户
    def test_create_user_returns_initial_password(self):
        body = self.client.post("/api/admin/users/create", {
            "mobile": "13900000010", "name": "新同事", "role_codes": ["sales"],
        }, format="json").json()
        self.assertEqual(body["code"], 0)
        self.assertTrue(body["data"]["initial_password"])
        user = SysUser.objects.get(mobile="13900000010")
        self.assertTrue(user.must_change_pwd)
        self.assertEqual(user.roles.first().code, "sales")

    def test_duplicate_mobile_rejected_with_number(self):
        body = self.client.post("/api/admin/users/create", {
            "mobile": "13900000003", "name": "重复", "role_codes": ["sales"],
        }, format="json").json()
        self.assertIn("13900000003", body["message"])

    def test_supplier_user_requires_supplier(self):
        body = self.client.post("/api/admin/users/create", {
            "mobile": "13900000011", "name": "供应商甲", "user_type": "supplier",
            "role_codes": ["sales"],
        }, format="json").json()
        self.assertIn("供应商", body["message"])

    def test_disable_user_kicks_session(self):
        uid = self.sales.id
        another = APIClient()
        token = another.post("/api/auth/login", {"mobile": "13900000003", "password": "Sales@123"},
                             format="json").json()["data"]["access_token"]
        another.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
        self.assertEqual(another.get("/api/me").status_code, 200)

        self.client.post(f"/api/admin/users/{uid}/status", {"status": "disabled"}, format="json")
        self.assertEqual(another.get("/api/me").status_code, 401)

    # ---------------------------------------------------------- 权限
    def test_user_without_perm_gets_403(self):
        self._login("13900000003", "Sales@123")
        resp = self.client.get("/api/admin/users")
        self.assertEqual(resp.status_code, 403)
        self.assertEqual(resp.json()["code"], 403)

    def test_permission_change_takes_effect_immediately(self):
        """改完权限必须立刻生效，不能等缓存过期。"""
        self._login("13900000003", "Sales@123")
        self.assertEqual(self.client.get("/api/admin/roles").status_code, 403)

        # 管理员给销售角色加上查看角色的权限
        perm = SysPermission.objects.get(code="admin:role:view")
        self._login(self.admin.mobile, "Admin@123")
        self.client.put(f"/api/admin/roles/{self.role_sales.id}/permissions",
                        {"permission_ids": [perm.id]}, format="json")

        self._login("13900000003", "Sales@123")
        self.assertEqual(self.client.get("/api/admin/roles").status_code, 200)

    # ---------------------------------------------------------- 角色
    def test_builtin_role_cannot_be_deleted(self):
        body = self.client.post(f"/api/admin/roles/{self.role_sales.id}/delete", {}, format="json").json()
        self.assertIn("不可删除", body["message"])

    def test_delete_role_makes_user_pending_role(self):
        role = SysRole.objects.create(code="qc_lead", name="质检主管")
        u = SysUser.objects.create(mobile="13900000020", name="临时", status=UserStatus.ACTIVE)
        u.set_password("Passw0rd1")
        u.save()
        SysUserRole.objects.create(user=u, role=role)

        body = self.client.post(f"/api/admin/roles/{role.id}/delete", {}, format="json").json()
        self.assertEqual(body["code"], 0)
        u.refresh_from_db()
        self.assertEqual(u.status, UserStatus.PENDING_ROLE)
        # 待分配角色的账号不能登录
        resp = APIClient().post("/api/auth/login", {"mobile": "13900000020", "password": "Passw0rd1"},
                                format="json")
        self.assertNotEqual(resp.json()["code"], 0)

    # ---------------------------------------------------------- 导入
    def _xlsx(self, rows) -> bytes:
        wb = Workbook()
        ws = wb.active
        ws.append(["姓名", "手机号", "角色编码", "用户类型", "供应商编码", "英文名", "邮箱"])
        for r in rows:
            ws.append(r)
        buf = io.BytesIO()
        wb.save(buf)
        return buf.getvalue()

    def test_import_skips_duplicates_but_keeps_others(self):
        content = self._xlsx([
            ["张三", "13900000030", "sales", "internal", "", "Zhang", ""],
            ["重复的", "13900000003", "sales", "internal", "", "", ""],  # 已存在
            ["李四", "13900000031", "sales", "internal", "", "Li", ""],
            ["格式错", "12345", "sales", "internal", "", "", ""],
        ])
        upload = io.BytesIO(content)
        upload.name = "users.xlsx"
        body = self.client.post("/api/admin/users/import", {"file": upload},
                                format="multipart").json()
        self.assertEqual(body["code"], 0)
        self.assertEqual(body["data"]["created"], 2)
        self.assertEqual(body["data"]["skipped"], 2)
        reasons = " ".join(x["reason"] for x in body["data"]["failed"])
        self.assertIn("13900000003", reasons)
        self.assertTrue(SysUser.objects.filter(mobile="13900000030").exists())
        self.assertTrue(SysUser.objects.filter(mobile="13900000031").exists())
