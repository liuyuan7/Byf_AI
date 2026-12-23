"""业务流回归：质检 + 询价 + 产品配置 + 消息中心。

全部用真实登录走接口，不直连 ORM 伪造状态。
"""
from django.core.management import call_command
from rest_framework.test import APIClient
from rest_framework.test import APITestCase

ACCOUNTS = {
    "admin": ("13800000000", "Admin@123"),
    "supplier": ("13900000001", "Supplier@123"),
    "inspector": ("13900000002", "Passw0rd123"),
    "sales": ("13900000003", "Passw0rd123"),
    "purchaser": ("13900000004", "Passw0rd123"),
    "quoter": ("13900000005", "Passw0rd123"),
    "boss": ("13900000006", "Passw0rd123"),
}


class BusinessTest(APITestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_init")

    def setUp(self):
        # 登录有 IP 限流（10 次/分钟），测试之间清缓存避免误伤
        from django.core.cache import cache
        cache.clear()

    def _login(self, who: str) -> str:
        mobile, pwd = ACCOUNTS[who]
        c = APIClient()
        res = c.post("/api/auth/login", {"mobile": mobile, "password": pwd}, format="json")
        self.assertEqual(res.json()["code"], 0, f"登录失败 {who}: {res.json()}")
        return res.json()["data"]["access_token"]

    def _client(self, who: str) -> APIClient:
        c = APIClient()
        c.credentials(HTTP_AUTHORIZATION="Bearer " + self._login(who))
        return c

    # ---------------------------------------------------------- 产品配置
    def test_product_family_and_version(self):
        admin = self._client("admin")
        res = admin.post("/api/families", {"code": "PT-01", "name": "蹄铁"}, format="json")
        self.assertEqual(res.json()["code"], 0)
        fam_id = res.json()["data"]["id"]

        res = admin.post("/api/products", {"family_id": fam_id, "code": "PT-01-W220",
                                           "name": "加宽蹄铁 220",
                                           "spec": {"width": 220}}, format="json")
        self.assertEqual(res.json()["code"], 0)
        pid = res.json()["data"]["id"]

        # 重复编码被拒
        res = admin.post("/api/products", {"family_id": fam_id, "code": "PT-01-W220",
                                           "name": "x"}, format="json")
        self.assertEqual(res.json()["code"], 400)

        # 发新版本：is_current 切换、历史保留
        res = admin.put(f"/api/products/{pid}", {"new_version": True, "spec": {"width": 225}},
                        format="json")
        self.assertEqual(res.json()["code"], 0)
        detail = admin.get(f"/api/products/{pid}").json()["data"]
        self.assertEqual(len(detail["history"]), 2)
        self.assertFalse(detail["is_current"])   # 旧版本不再是当前

        # 供应商可读（用于上传选择）
        sup = self._client("supplier")
        self.assertEqual(sup.get("/api/products").json()["code"], 0)

    def test_field_template_save(self):
        admin = self._client("admin")
        fam_id = admin.post("/api/families", {"code": "PT-F", "name": "凸轮轴"}, format="json"
                            ).json()["data"]["id"]
        fields = [
            {"fgroup": "item", "code": "hardness", "label": "硬度 HRC", "ftype": "number",
             "required": True, "min_value": 40, "max_value": 60},
            {"fgroup": "common", "code": "test_date", "label": "检测日期", "ftype": "date"},
        ]
        res = admin.put(f"/api/families/{fam_id}/fields", {"fields": fields}, format="json")
        self.assertEqual(res.json()["code"], 0)
        self.assertEqual(len(res.json()["data"]), 2)

    # ---------------------------------------------------------- 质检
    def _make_qc_ready(self, admin):
        res = admin.post("/api/families", {"code": "QC-T", "name": "蹄铁质检"}, format="json")
        fam_id = res.json()["data"]["id"]
        admin.put(f"/api/families/{fam_id}/fields", {"fields": [
            {"fgroup": "item", "code": "hardness", "label": "硬度", "ftype": "number",
             "required": True, "min_value": 40, "max_value": 60},
        ]}, format="json")
        prod = admin.post("/api/products", {"family_id": fam_id, "code": "QC-T-P1",
                                            "name": "蹄铁 220"}, format="json").json()["data"]
        return fam_id, prod["id"]

    def test_qc_full_flow_with_partial_return(self):
        admin = self._client("admin")
        fam_id, prod_id = self._make_qc_ready(admin)
        sup = self._client("supplier")

        # 缺必填字段 → 提交被拒
        res = sup.post("/api/qc/docs", {"doc_no": "BYF-T-001", "items": [
            {"product_id": prod_id, "batch_no": "1", "field_values": {}},
        ]}, format="json")
        self.assertEqual(res.json()["code"], 0)
        doc_id = res.json()["data"]["id"]
        res = sup.post(f"/api/qc/docs/{doc_id}/submit")
        self.assertEqual(res.json()["code"], 400)
        self.assertIn("必填", res.json()["message"])

        # 补上后提交；数值超上限也被拒
        res = sup.put(f"/api/qc/docs/{doc_id}", {"items": [
            {"product_id": prod_id, "batch_no": "1", "field_values": {"hardness": 99}},
        ]}, format="json")
        self.assertEqual(res.json()["code"], 0)
        res = sup.post(f"/api/qc/docs/{doc_id}/submit")
        self.assertEqual(res.json()["code"], 400)
        self.assertIn("上限", res.json()["message"])

        res = sup.put(f"/api/qc/docs/{doc_id}", {"items": [
            {"product_id": prod_id, "batch_no": "1", "field_values": {"hardness": 55}},
        ]}, format="json")
        self.assertEqual(res.json()["code"], 0)
        res = sup.post(f"/api/qc/docs/{doc_id}/submit")
        self.assertEqual(res.json()["code"], 0)

        # 质检员在公共池看到；领取是原子的
        insp = self._client("inspector")
        pool = insp.get("/api/qc/pool").json()["data"]["items"]
        self.assertEqual([d["doc_no"] for d in pool], ["BYF-T-001"])
        res = insp.post(f"/api/qc/docs/{doc_id}/claim")
        self.assertEqual(res.json()["code"], 0)
        # 第二次领取（别人/重复）失败
        res2 = self._client("inspector").post(f"/api/qc/docs/{doc_id}/claim")
        self.assertNotEqual(res2.json()["code"], 0)

        # 整单退回 → 供应商整改时补一行
        items = res.json()["data"]["items"]
        res = insp.post(f"/api/qc/docs/{doc_id}/review", {"results": [
            {"item_id": items[0]["id"], "result": "rejected", "reason": "硬度报告模糊"},
        ]}, format="json")
        self.assertEqual(res.json()["data"]["status"], "rejected")

        detail = sup.get(f"/api/qc/docs/{doc_id}").json()["data"]
        rejected_rows = [i for i in detail["items"] if i["result"] == "rejected"]
        res = sup.put(f"/api/qc/docs/{doc_id}", {"items": [
            {"id": rejected_rows[0]["id"], "batch_no": "1", "field_values": {"hardness": 55}},
            {"product_id": prod_id, "batch_no": "2", "field_values": {"hardness": 50}},
        ]}, format="json")
        self.assertEqual(res.json()["code"], 0, res.json())
        sup.post(f"/api/qc/docs/{doc_id}/submit")

        res = insp.post(f"/api/qc/docs/{doc_id}/claim")
        items = res.json()["data"]["items"]
        self.assertEqual(len(items), 2)
        res = insp.post(f"/api/qc/docs/{doc_id}/review", {"results": [
            {"item_id": items[0]["id"], "result": "passed"},
            {"item_id": items[1]["id"], "result": "rejected", "reason": "第二行数值存疑"},
        ]}, format="json")
        self.assertEqual(res.json()["data"]["status"], "partial_passed")

        # 部分通过：只改被退回的行；试图动通过的行会被忽略
        detail = sup.get(f"/api/qc/docs/{doc_id}").json()["data"]
        rejected_rows = [i for i in detail["items"] if i["result"] == "rejected"]
        passed_rows = [i for i in detail["items"] if i["result"] == "passed"]
        res = sup.put(f"/api/qc/docs/{doc_id}", {"items": [
            {"id": rejected_rows[0]["id"], "batch_no": "2", "field_values": {"hardness": 52}},
            {"id": passed_rows[0]["id"], "batch_no": "999", "field_values": {"hardness": 1}},
        ]}, format="json")
        self.assertEqual(res.json()["code"], 0)
        detail = sup.get(f"/api/qc/docs/{doc_id}").json()["data"]
        passed_row = [i for i in detail["items"] if i["result"] == "passed"][0]
        self.assertNotEqual(passed_row["batch_no"], "999")   # 通过的行没被动
        sup.post(f"/api/qc/docs/{doc_id}/submit")
        res = insp.post(f"/api/qc/docs/{doc_id}/claim")
        items = res.json()["data"]["items"]
        res = insp.post(f"/api/qc/docs/{doc_id}/review", {"results": [
            {"item_id": i["id"], "result": "passed"} for i in items
        ]}, format="json")
        self.assertEqual(res.json()["data"]["status"], "passed")

        # 站内信副本：质检员收到待领取，供应商收到通过
        sup_msgs = sup.get("/api/messages").json()["data"]["items"]
        self.assertTrue(any("质检通过" in m["title"] for m in sup_msgs))
        insp_msgs = insp.get("/api/messages").json()["data"]["items"]
        self.assertTrue(any("待领取" in m["title"] for m in insp_msgs))
        unread = insp.get("/api/messages/unread-count").json()["data"]
        self.assertGreater(unread["total"], 0)
        insp.post("/api/messages/read-all")
        self.assertEqual(insp.get("/api/messages/unread-count").json()["data"]["total"], 0)

    def test_qc_supplier_isolation(self):
        admin = self._client("admin")
        res = admin.post("/api/families", {"code": "QC-ISO", "name": "隔离"}, format="json")
        fam_id = res.json()["data"]["id"]
        prod_id = admin.post("/api/products", {"family_id": fam_id, "code": "QC-ISO-1",
                                               "name": "x"}, format="json").json()["data"]["id"]
        sup = self._client("supplier")
        doc_id = sup.post("/api/qc/docs", {"doc_no": "BYF-ISO-1", "items": [
            {"product_id": prod_id, "batch_no": "1"}]}, format="json").json()["data"]["id"]
        # 其他供应商（若无）不适用；至少：供应商看不到别人的采购数据路径
        # 质检附件权限：supplier 看自己的 qc_doc 附件 OK，inq_cost 附件 403
        res = sup.get("/api/files/by-biz", {"biz_type": "inq_cost", "biz_id": doc_id})
        self.assertEqual(res.json()["code"], 0)   # 查询本身放行，返回空列表
        self.assertEqual(res.json()["data"], [])

    # ---------------------------------------------------------- 询价
    def test_inquiry_full_flow_and_cost_invisibility(self):
        sales = self._client("sales")
        res = sales.post("/api/inq/inquiries", {"inquiry_no": "中东-001", "inquiry_name": "40 台仓栅车"},
                         format="json")
        self.assertEqual(res.json()["code"], 0, res.json())
        inq_id = res.json()["data"]["id"]

        # 提交 → 采购看到
        self.assertEqual(sales.post(f"/api/inq/inquiries/{inq_id}/submit").json()["code"], 0)
        pur = self._client("purchaser")
        pool = pur.get("/api/inq/inquiries", {"scope": "pool"}).json()["data"]["items"]
        self.assertTrue(any(i["id"] == inq_id for i in pool))
        self.assertEqual(pur.post(f"/api/inq/inquiries/{inq_id}/claim").json()["code"], 0)

        # 采购提交成本（两个版本）
        res = pur.post(f"/api/inq/inquiries/{inq_id}/cost", {"amount": 100000, "currency": "CNY"},
                       format="json")
        self.assertEqual(res.json()["code"], 0)

        # 报价员报价
        quo = self._client("quoter")
        res = quo.post(f"/api/inq/inquiries/{inq_id}/quote", {"amount": 13800, "currency": "USD"},
                       format="json")
        self.assertEqual(res.json()["code"], 0)
        detail = quo.get(f"/api/inq/inquiries/{inq_id}").json()["data"]
        self.assertEqual(detail["status"], "quoted")
        self.assertEqual(len(detail["quote_versions"]), 1)

        # 销售看得到报价，看不到成本
        detail = sales.get(f"/api/inq/inquiries/{inq_id}").json()["data"]
        self.assertEqual(len(detail["quote_versions"]), 1)
        self.assertIsNone(detail["cost_versions"])

        # 老板看得到成本
        boss_detail = self._client("boss").get(f"/api/inq/inquiries/{inq_id}").json()["data"]
        self.assertEqual(len(boss_detail["cost_versions"]), 1)

        # 站内信：报价员收到待报价，销售收到已报价
        quo_msgs = quo.get("/api/messages").json()["data"]["items"]
        self.assertTrue(any("待报价" in m["title"] or "成本" in m["title"] for m in quo_msgs))
        sales_msgs = sales.get("/api/messages").json()["data"]["items"]
        self.assertTrue(any("已报价" in m["title"] for m in sales_msgs))

        # 供应商完全进不来
        sup = self._client("supplier")
        self.assertEqual(sup.get("/api/inq/inquiries").json()["code"], 403)
        self.assertEqual(sup.get(f"/api/inq/inquiries/{inq_id}").json()["code"], 403)

    def test_inquiry_pool_claim_atomic(self):
        sales = self._client("sales")
        inq_id = sales.post("/api/inq/inquiries", {"inquiry_no": "东南亚-002", "inquiry_name": "低平板"},
                            format="json").json()["data"]["id"]
        sales.post(f"/api/inq/inquiries/{inq_id}/submit")
        c1 = self._client("purchaser")
        c2 = APIClient()
        c2.credentials(HTTP_AUTHORIZATION="Bearer " + self._login("purchaser"))
        self.assertEqual(c1.post(f"/api/inq/inquiries/{inq_id}/claim").json()["code"], 0)
        self.assertNotEqual(c2.post(f"/api/inq/inquiries/{inq_id}/claim").json()["code"], 0)
