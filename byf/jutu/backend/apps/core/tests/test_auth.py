"""登录认证测试。重点验证"不泄露信息"和"锁定逻辑"这两条容易被写反的地方。"""
import datetime as dt

from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.core.models import SysPermission, SysRole, SysRolePermission, SysUser, SysUserRole, UserStatus


class AuthTest(TestCase):
    def setUp(self):
        from django.core.cache import cache

        cache.clear()  # 清掉 IP 限流与权限缓存，避免用例之间互相影响
        self.client = APIClient()
        self.perm_login = SysPermission.objects.create(code="admin:entry", name="进入后台", ptype="page")
        self.role_admin = SysRole.objects.create(code="admin", name="管理员", is_builtin=True)
        self.role_sales = SysRole.objects.create(code="sales", name="销售", is_builtin=True)
        SysRolePermission.objects.create(role=self.role_admin, permission=self.perm_login)

        self.admin = SysUser.objects.create(mobile="13800000000", name="管理员",
                                            status=UserStatus.ACTIVE, must_change_pwd=False)
        self.admin.set_password("Admin@123")
        self.admin.save()
        SysUserRole.objects.create(user=self.admin, role=self.role_admin)

        self.sales = SysUser.objects.create(mobile="13900000003", name="销售",
                                            status=UserStatus.ACTIVE)
        self.sales.set_password("Sales@123")
        self.sales.save()
        SysUserRole.objects.create(user=self.sales, role=self.role_sales)

    def login(self, mobile, pwd, admin_entry=False):
        url = "/api/auth/admin-login" if admin_entry else "/api/auth/login"
        return self.client.post(url, {"mobile": mobile, "password": pwd}, format="json")

    # ------------------------------------------------------------ 正常路径
    def test_login_success_returns_tokens_and_perms(self):
        resp = self.login("13800000000", "Admin@123")
        body = resp.json()
        self.assertEqual(body["code"], 0)
        self.assertTrue(body["data"]["access_token"])
        self.assertIn("admin:entry", body["data"]["permissions"])
        self.assertEqual(body["data"]["user"]["mobile"], "13800000000")

    def test_wrong_password_returns_generic_message(self):
        resp = self.login("13800000000", "wrong")
        self.assertEqual(resp.status_code, 401)
        self.assertEqual(resp.json()["message"], "账号或密码错误")

    def test_disabled_user_message_identical_to_wrong_password(self):
        """停用账号必须和密码错误长得一模一样，否则就是账号探测接口。"""
        self.sales.status = UserStatus.DISABLED
        self.sales.save(update_fields=["status"])
        resp = self.login("13900000003", "Sales@123")
        self.assertEqual(resp.json()["message"], "账号或密码错误")

    def test_locked_user_cannot_login_even_with_correct_password(self):
        self.sales.locked_until = timezone.now() + dt.timedelta(minutes=20)
        self.sales.save(update_fields=["locked_until"])
        resp = self.login("13900000003", "Sales@123")
        self.assertEqual(resp.json()["message"], "账号或密码错误")

    def test_five_failures_lock_account(self):
        for _ in range(5):
            self.login("13900000003", "bad")
        self.sales.refresh_from_db()
        self.assertIsNotNone(self.sales.locked_until)
        # 锁定后即使密码正确也进不去
        resp = self.login("13900000003", "Sales@123")
        self.assertEqual(resp.json()["message"], "账号或密码错误")

    def test_failed_count_not_accumulated_while_locked(self):
        """锁定期内继续试错不应无限延长锁定时间。"""
        for _ in range(5):
            self.login("13900000003", "bad")
        self.sales.refresh_from_db()
        locked_until = self.sales.locked_until
        for _ in range(3):
            self.login("13900000003", "bad")
        self.sales.refresh_from_db()
        self.assertEqual(self.sales.locked_until, locked_until)

    # ------------------------------------------------------------ 管理入口
    def test_admin_entry_rejected_for_normal_role(self):
        resp = self.login("13900000003", "Sales@123", admin_entry=True)
        self.assertEqual(resp.json()["message"], "账号或密码错误")

    def test_admin_entry_ok_for_admin(self):
        resp = self.login("13800000000", "Admin@123", admin_entry=True)
        self.assertEqual(resp.json()["code"], 0)

    # ------------------------------------------------------------ 会话
    def test_me_requires_token(self):
        resp = self.client.get("/api/me")
        self.assertEqual(resp.status_code, 401)

    def test_me_returns_current_user(self):
        token = self.login("13800000000", "Admin@123").json()["data"]["access_token"]
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
        body = self.client.get("/api/me").json()
        self.assertEqual(body["data"]["user"]["id"], self.admin.id)

    def test_logout_invalidates_old_token(self):
        token = self.login("13800000000", "Admin@123").json()["data"]["access_token"]
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
        self.client.post("/api/auth/logout")
        # 旧 token 应立刻失效（token_version 递增）
        resp = self.client.get("/api/me")
        self.assertEqual(resp.status_code, 401)

    def test_change_password_requires_old_password(self):
        token = self.login("13800000000", "Admin@123").json()["data"]["access_token"]
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
        body = self.client.post("/api/me/password",
                                {"old_password": "bad", "new_password": "NewPass123"}).json()
        self.assertNotEqual(body["code"], 0)

    def test_weak_password_rejected(self):
        token = self.login("13800000000", "Admin@123").json()["data"]["access_token"]
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
        body = self.client.post("/api/me/password",
                                {"old_password": "Admin@123", "new_password": "12345678"}).json()
        self.assertIn("字母", body["message"])

    def test_change_password_then_login_with_new(self):
        token = self.login("13800000000", "Admin@123").json()["data"]["access_token"]
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
        self.client.post("/api/me/password",
                         {"old_password": "Admin@123", "new_password": "NewPass123"})
        resp = self.login("13800000000", "NewPass123")
        self.assertEqual(resp.json()["code"], 0)
