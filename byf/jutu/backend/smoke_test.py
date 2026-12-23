"""BYF·聚途平台 后端冒烟测试（不需要任何接口工具，requests 已在依赖里）。

用法（先 run_dev.bat 起服务，另开一个命令行）：

    cd backend
    .venv\\Scripts\\python.exe smoke_test.py                # 只读检查（不写数据）
    .venv\\Scripts\\python.exe smoke_test.py --full         # 加写操作：建临时用户、传附件
    .venv\\Scripts\\python.exe smoke_test.py --base http://127.0.0.1:8011

退出码 0 = 全部通过，1 = 有失败（可用于 CI）。

覆盖场景：
    只读    健康检查 / 管理员登录 / 当前用户与权限 / 用户·角色·供应商·审计列表 /
            权限树 / 错误密码被拒(401+统一文案) / 未带 token 被拒(401)
    --full  创建临时用户 → 用初始密码登录(强制改密) → 停用后登录被拒 →
            上传附件 → 下载比对内容 → 删除附件（临时用户保留，作为测试留痕）
"""

from __future__ import annotations

import argparse
import io
import sys

import requests

ADMIN_MOBILE = "13800000000"
ADMIN_PWD = "Admin@123"
SMOKE_MOBILE = "19900000099"      # 冒烟测试专用手机号，重复运行会先清理再建

PASS: list[str] = []
FAIL: list[str] = []


def check(name: str, cond: bool, detail: str = "") -> None:
    if cond:
        PASS.append(name)
        print("  [OK]   " + name)
    else:
        FAIL.append(name)
        print("  [FAIL] " + name + ("   <- " + detail if detail else ""))


class Client:
    def __init__(self, base: str):
        self.base = base.rstrip("/")
        self.token = ""

    def _headers(self) -> dict:
        h = {}
        if self.token:
            h["Authorization"] = "Bearer " + self.token
        return h

    def get(self, path: str, **kw) -> requests.Response:
        return requests.get(self.base + path, headers=self._headers(), timeout=10, **kw)

    def post(self, path: str, json=None, **kw) -> requests.Response:
        return requests.post(self.base + path, headers=self._headers(), json=json, timeout=10, **kw)


def read_only_checks(c: Client) -> None:
    print("\n-- 只读检查 --")

    r = c.get("/api/health")
    body = _json(r)
    check("健康检查 /api/health", r.status_code == 200 and body.get("code") == 0
          and (body.get("data") or {}).get("db") is True, str(body)[:120])

    r = c.post("/api/auth/login", json={"mobile": ADMIN_MOBILE, "password": ADMIN_PWD})
    body = _json(r)
    data = body.get("data") or {}
    check("管理员登录", body.get("code") == 0 and data.get("access_token"),
          str(body)[:160])
    c.token = data.get("access_token", "")
    check("登录返回权限码", len(data.get("permissions") or []) > 20,
          "实际 %d 个" % len(data.get("permissions") or []))
    check("登录返回菜单", len(data.get("menus") or []) > 0)

    r = c.get("/api/me")
    body = _json(r)
    check("当前用户 /api/me", body.get("code") == 0
          and ((body.get("data") or {}).get("user") or {}).get("mobile") == ADMIN_MOBILE
          and len((body.get("data") or {}).get("permissions") or []) > 20, str(body)[:120])

    r = c.get("/api/admin/users")
    body = _json(r)
    check("用户列表", body.get("code") == 0 and (body.get("data") or {}).get("total", 0) >= 7,
          str(body)[:120])

    r = c.get("/api/admin/roles")
    body = _json(r)
    roles = body.get("data") or []
    check("7 个内置角色", body.get("code") == 0 and len(roles) >= 7,
          "实际 %d 个" % len(roles))

    r = c.get("/api/admin/permissions/tree")
    body = _json(r)
    check("权限树", body.get("code") == 0 and len(body.get("data") or []) >= 4,
          "实际 %d 个模块" % len(body.get("data") or []))

    r = c.get("/api/suppliers")
    body = _json(r)
    check("供应商列表", body.get("code") == 0, str(body)[:120])

    r = c.get("/api/admin/audit-logs")
    body = _json(r)
    check("审计日志", body.get("code") == 0, str(body)[:120])

    r = c.post("/api/auth/login", json={"mobile": ADMIN_MOBILE, "password": "wrong-password"})
    body = _json(r)
    check("错误密码被拒", r.status_code == 401 and body.get("message") == "账号或密码错误",
          "http=%s msg=%s" % (r.status_code, body.get("message")))

    r = requests.get(c.base + "/api/admin/users", timeout=10)   # 故意不带 token
    check("未带 token 被拒", r.status_code == 401, "http=%s" % r.status_code)


def write_checks(c: Client) -> None:
    print("\n-- 写操作检查（--full） --")

    # 清理上一次冒烟留下的同名账号：存在则重置密码并重新启用，供本轮测试
    r = c.get("/api/admin/users", params={"keyword": SMOKE_MOBILE})
    for item in (_json(r).get("data") or {}).get("items", []):
        if item.get("mobile") == SMOKE_MOBILE:
            c.post("/api/admin/users/%s/reset-password" % item["id"],
                   json={"new_password": "Smoke@12345"})
            c.post("/api/admin/users/%s/status" % item["id"], json={"status": "active"})

    r = c.post("/api/admin/users/create", json={
        "mobile": SMOKE_MOBILE, "name": "冒烟测试", "user_type": "internal",
        "role_codes": ["sales"], "password": "Smoke@12345",
    })
    body = _json(r)
    uid = (body.get("data") or {}).get("id")
    if not uid:                      # 已存在（上轮留下）：查出 id 继续测
        r2 = c.get("/api/admin/users", params={"keyword": SMOKE_MOBILE})
        for item in (_json(r2).get("data") or {}).get("items", []):
            if item.get("mobile") == SMOKE_MOBILE:
                uid = item["id"]
    check("创建临时用户", bool(uid), str(body)[:160])

    r = requests.post(c.base + "/api/auth/login", timeout=10,
                      json={"mobile": SMOKE_MOBILE, "password": "Smoke@12345"})
    body = _json(r)
    new_user = body.get("data") or {}
    check("临时用户首次登录", body.get("code") == 0
          and (new_user.get("user") or {}).get("must_change_pwd") is True, str(body)[:160])

    r = c.post("/api/admin/users/%s/status" % uid, json={"status": "disabled"})
    check("停用临时用户", _json(r).get("code") == 0, str(r.text)[:120])

    r = requests.post(c.base + "/api/auth/login", timeout=10,
                      json={"mobile": SMOKE_MOBILE, "password": "Smoke@12345"})
    check("停用后登录被拒(401)", r.status_code == 401, "http=%s" % r.status_code)

    # 附件：上传 → 下载比对 → 删除
    payload = ("BYF smoke test " + __import__("datetime").datetime.now().isoformat()).encode("utf-8")
    files = {"file": ("smoke_test.png", io.BytesIO(payload), "image/png")}
    r = requests.post(c.base + "/api/files", headers=c._headers(), timeout=10,
                      data={"biz_type": "user_import", "biz_id": uid}, files=files)
    body = _json(r)
    att_id = (body.get("data") or {}).get("id")
    check("上传附件", body.get("code") == 0 and att_id, str(body)[:160])

    r = c.get("/api/files/%s" % att_id)
    check("下载附件内容一致", r.status_code == 200 and r.content == payload,
          "http=%s len=%s" % (r.status_code, len(r.content)))

    r = c.post("/api/files/%s/delete" % att_id)
    check("删除附件", _json(r).get("code") == 0, str(r.text)[:120])


def _json(r: requests.Response) -> dict:
    try:
        return r.json()
    except ValueError:
        return {}


def main() -> int:
    ap = argparse.ArgumentParser(description="聚途平台后端冒烟测试")
    ap.add_argument("--base", default="http://127.0.0.1:8000")
    ap.add_argument("--full", action="store_true", help="包含写操作")
    args = ap.parse_args()

    c = Client(args.base)
    print("=" * 60)
    print("  BYF·聚途平台 后端冒烟测试  ->  %s" % c.base)
    print("=" * 60)

    try:
        read_only_checks(c)
        if args.full:
            write_checks(c)
    except requests.ConnectionError:
        print("\n[X] 连不上 %s —— 服务没起？先运行 run_dev.bat，或用 --base 指定地址。" % c.base)
        return 1

    print()
    print("-" * 60)
    print("  通过 %d 项，失败 %d 项" % (len(PASS), len(FAIL)))
    for name in FAIL:
        print("    失败：" + name)
    print("-" * 60)
    return 0 if not FAIL else 1


if __name__ == "__main__":
    sys.exit(main())
