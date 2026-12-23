#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
钉钉机器人 · 接收回调的最小服务（零依赖，只用标准库）

⚠️ 重要前提：**自定义群机器人（webhook）不支持回调**，只能发不能收。
   要让钉钉把消息/事件推给你的平台，必须在钉钉开放平台建「企业内部应用」，
   在应用里开机器人，并配置「消息接收地址」+「加密 Token / EncodingAESKey」。
   本脚本就是用来验证那个接收地址能不能通。

用法：
    # 1. 先自测（不联网、不需要钉钉，验证 HTTP + 验签 + 解密整条链路）
    python dingtalk_callback_server.py --selftest

    # 2. 正式起服务
    python dingtalk_callback_server.py --token mytoken \
        --aes-key "43位的EncodingAESKey" \
        --owner-key "dingxxxxxx"      # 企业 corpId 或应用 AppKey
    # 默认监听 0.0.0.0:8000，接收地址形如 http://你的公网域名/dingtalk/callback

    # 3. 也可以用环境变量
    set DINGTALK_CALLBACK_TOKEN=mytoken
    set DINGTALK_CALLBACK_AES_KEY=xxxx
    set DINGTALK_CALLBACK_OWNER_KEY=dingxxxx

钉钉要求：收到加密推送后，必须原样回一个加密的 "success"，
否则钉钉会认为投递失败并反复重推（最多 3 次）。
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dingtalk_crypto import DingTalkCrypto  # noqa: E402

CRYPTO: DingTalkCrypto | None = None
PATH_CALLBACK = "/dingtalk/callback"


class Handler(BaseHTTPRequestHandler):
    server_version = "JuTuDingTalkTest/1.0"

    # 让日志走自己的格式，别太吵
    def log_message(self, fmt, *args):  # noqa: D102
        sys.stdout.write(f"[{time.strftime('%H:%M:%S')}] {self.address_string()} {fmt % args}\n")

    def _json(self, code: int, obj: dict):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/health":
            self._json(200, {"status": "ok", "path": PATH_CALLBACK})
        elif path == PATH_CALLBACK:
            self._json(200, {"msg": "回调地址存活，请用 POST 投递加密消息", "expect": "POST JSON {'encrypt': '...'}"})
        else:
            self._json(404, {"error": "not found", "hint": f"请把钉钉回调地址指向 {PATH_CALLBACK}"})

    def do_POST(self):
        path = urlparse(self.path).path
        if path != PATH_CALLBACK:
            self._json(404, {"error": "not found", "hint": f"请把钉钉回调地址指向 {PATH_CALLBACK}"})
            return

        query = parse_qs(urlparse(self.path).query)
        flat_q = {k: v[0] for k, v in query.items()}
        # 钉钉历史上用过 signature / msg_signature / sign 几种叫法，全都认
        signature = flat_q.get("signature") or flat_q.get("msg_signature") or flat_q.get("sign", "")
        timestamp = flat_q.get("timestamp") or flat_q.get("timeStamp", "")
        nonce = flat_q.get("nonce", "")

        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length).decode("utf-8", "ignore") if length else ""

        print("\n" + "-" * 64)
        print(f"收到投递  query={flat_q}")
        print(f"原始报文  {raw[:500]}")

        try:
            body = json.loads(raw) if raw.strip().startswith("{") else {}
        except json.JSONDecodeError:
            body = {}

        encrypt = body.get("encrypt", "")
        if not encrypt:
            # 没加密：可能测试工具直连，或回调没开加密。按明文处理，方便排查。
            print("[WARN] 报文里没有 encrypt 字段，按明文处理")
            print("明文内容  ", raw[:1000])
            self._json(200, {"msg": "plaintext received"})
            return

        assert CRYPTO is not None
        if signature and not CRYPTO.verify(signature, timestamp, nonce, encrypt):
            print("[FAIL] 签名校验不通过：Token 与钉钉侧不一致，或时间戳偏移过大")
            self._json(401, {"error": "signature mismatch", "got": signature,
                             "expect": CRYPTO.signature(timestamp, nonce, encrypt)})
            return

        try:
            plain = CRYPTO.decrypt(encrypt)
        except Exception as e:  # noqa: BLE001
            print(f"[FAIL] 解密失败：{e}")
            self._json(400, {"error": "decrypt failed", "detail": str(e)})
            return

        print("解密成功  ", plain[:1000])
        try:
            event = json.loads(plain)
            print("事件类型  ", event.get("EventType") or event.get("eventType") or "(无)")
            print("发送人    ", (event.get("senderNick") or event.get("senderStaffId") or "-"))
        except json.JSONDecodeError:
            print("(明文不是 JSON，可能只是地址校验包)")

        # 必须回加密的 success
        reply = CRYPTO.reply_envelope("success", timestamp, nonce)
        print("已回执    success（加密）")
        self._json(200, reply)


def build_demo_crypto() -> DingTalkCrypto:
    import base64
    aes_key = base64.b64encode(bytes(range(32))).decode().rstrip("=")
    return DingTalkCrypto("selftest-token", aes_key, "ding_selftest")


def selftest() -> int:
    """起一个临时服务，自己给自己发一条带签名的加密消息，走完整链路"""
    global CRYPTO
    CRYPTO = build_demo_crypto()
    port = 18080
    httpd = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    print(f"[selftest] 本地服务已起在 127.0.0.1:{port}{PATH_CALLBACK}")

    sample = json.dumps({
        "EventType": "chatbot_message",
        "senderNick": "测试同学",
        "text": {"content": "聚途平台回调自测"},
    }, ensure_ascii=False)
    encrypt = CRYPTO.encrypt(sample)
    timestamp, nonce = "1700000000000", "nonce123"
    sig = CRYPTO.signature(timestamp, nonce, encrypt)

    url = f"http://127.0.0.1:{port}{PATH_CALLBACK}?signature={sig}&timestamp={timestamp}&nonce={nonce}"
    req = urllib.request.Request(
        url, data=json.dumps({"encrypt": encrypt}).encode("utf-8"),
        headers={"Content-Type": "application/json"}, method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            result = json.loads(resp.read().decode("utf-8"))
    except Exception as e:  # noqa: BLE001
        print(f"[FAIL] 投递请求失败：{e}")
        httpd.shutdown()
        return 1

    ok = True
    if "encrypt" not in result:
        print("[FAIL] 应答里没有加密的 success")
        ok = False
    else:
        assert CRYPTO is not None
        if CRYPTO.decrypt(result["encrypt"]) != "success":
            print("[FAIL] 应答解密结果不是 success")
            ok = False

    # 再验一次：错误签名必须被拒
    bad_url = f"http://127.0.0.1:{port}{PATH_CALLBACK}?signature={'0' * 40}&timestamp={timestamp}&nonce={nonce}"
    bad_req = urllib.request.Request(
        bad_url, data=json.dumps({"encrypt": encrypt}).encode("utf-8"),
        headers={"Content-Type": "application/json"}, method="POST",
    )
    try:
        urllib.request.urlopen(bad_req, timeout=10)
        print("[FAIL] 错误签名没有被拒绝")
        ok = False
    except urllib.error.HTTPError as e:
        if e.code == 401:
            pass  # 预期
        else:
            print(f"[FAIL] 错误签名返回了 {e.code}，预期 401")
            ok = False

    httpd.shutdown()
    print("\n[selftest] 结果：" + ("全部通过，HTTP + 验签 + 解密 + 加密回执 都正常" if ok else "存在失败项，见上"))
    return 0 if ok else 1


def main(argv=None) -> int:
    global CRYPTO
    parser = argparse.ArgumentParser(description="钉钉机器人回调接收测试服务")
    parser.add_argument("--token", default=os.getenv("DINGTALK_CALLBACK_TOKEN", ""))
    parser.add_argument("--aes-key", default=os.getenv("DINGTALK_CALLBACK_AES_KEY", ""))
    parser.add_argument("--owner-key", default=os.getenv("DINGTALK_CALLBACK_OWNER_KEY", ""),
                        help="企业 corpId 或应用 AppKey")
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--selftest", action="store_true", help="本地自测，不需要钉钉")
    args = parser.parse_args(argv)

    if args.selftest:
        return selftest()

    missing = [n for n, v in (("--token", args.token), ("--aes-key", args.aes_key),
                              ("--owner-key", args.owner_key)) if not v]
    if missing:
        print(f"[ERROR] 缺少必填参数：{', '.join(missing)}", file=sys.stderr)
        print("        自测可以先跑：python dingtalk_callback_server.py --selftest", file=sys.stderr)
        return 2

    CRYPTO = DingTalkCrypto(args.token, args.aes_key, args.owner_key)
    print("=" * 64)
    print(f"监听地址 : http://{args.host}:{args.port}{PATH_CALLBACK}")
    print(f"健康检查 : http://{args.host}:{args.port}/health")
    print("钉钉后台 : 开发配置 → 消息接收地址，填上面的公网地址（需 https 或内网穿透）")
    print("=" * 64)

    httpd = ThreadingHTTPServer((args.host, args.port), Handler)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\n已停止")
    finally:
        httpd.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
