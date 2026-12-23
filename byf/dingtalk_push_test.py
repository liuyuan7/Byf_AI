#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
钉钉自定义群机器人 · 加签推送连通性测试（零依赖，只用标准库）

用途：验证「聚途平台 → 钉钉群」这条消息通道是否打通。

用法：
    # 1. 直接命令行传参
    python dingtalk_push_test.py --webhook "https://oapi.dingtalk.com/robot/send?access_token=xxx" \
                                 --secret "SECxxxxxxxx" \
                                 --msg "聚途平台连通性测试"

    # 2. 或用环境变量（推荐，避免密钥落到命令历史里）
    set DINGTALK_WEBHOOK=https://oapi.dingtalk.com/robot/send?access_token=xxx
    set DINGTALK_SECRET=SECxxxxxxxx
    python dingtalk_push_test.py --msg "聚途平台连通性测试"

    # 3. 先只看签名后的 URL，不真发
    python dingtalk_push_test.py --dry-run

    # 4. 发 Markdown 并 @所有人
    python dingtalk_push_test.py --type markdown --at-all

返回码：0 = 钉钉返回 errcode 0，成功；非 0 = 失败（具体原因见输出）
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import hmac
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

DEFAULT_WEBHOOK = os.getenv("DINGTALK_WEBHOOK", "").strip()
DEFAULT_SECRET = os.getenv("DINGTALK_SECRET", "").strip()

# 钉钉常见错误码 → 人话
ERRCODE_HINT = {
    0: "发送成功",
    300001: "access_token 无效，检查机器人是否被移除或 token 复制错了",
    300005: "token 不存在：机器人已被删除，或 access_token 复制时少了字符",
    310000: "安全设置校验失败：加签不对 / 关键词没命中 / 出口 IP 不在白名单（三种最常见）",
    130101: "发送过于频繁被限流，钉钉限制每分钟 20 条",
    400013: "消息内容为空",
    400101: "消息体格式错误",
}


def sign(secret: str) -> dict:
    """钉钉加签：HmacSHA256(secret, "timestamp\\nsecret") → base64

    注意：这里只返回未编码的 base64，交给 build_url 里的 urlencode 统一编码一次。
    如果这里先 quote_plus、后面又 urlencode，就会变成双重编码（%252F），
    钉钉会直接返回 310000 签名校验失败 —— 这是钉钉 Python 示例最常见的坑。
    """
    timestamp = str(round(time.time() * 1000))
    string_to_sign = f"{timestamp}\n{secret}"
    digest = hmac.new(secret.encode("utf-8"), string_to_sign.encode("utf-8"), hashlib.sha256).digest()
    return {"timestamp": timestamp, "sign": base64.b64encode(digest).decode("ascii")}


def build_url(webhook: str, secret: str | None) -> str:
    if not secret:
        return webhook
    sep = "&" if "?" in webhook else "?"
    return webhook + sep + urllib.parse.urlencode(sign(secret))


def mask(url: str) -> str:
    """打日志时隐去 token，别把凭证贴到聊天记录里"""
    if "access_token=" not in url:
        return url
    head, _, tail = url.partition("access_token=")
    token, sep, rest = tail.partition("&")
    shown = token[:6] + "***" + token[-4:] if len(token) > 12 else "***"
    return f"{head}access_token={shown}{sep}{rest}"


def build_payload(msg: str, msg_type: str, at_all: bool, at_mobiles: list[str]) -> dict:
    if msg_type == "text":
        payload = {"msgtype": "text", "text": {"content": msg}}
    elif msg_type == "markdown":
        payload = {
            "msgtype": "markdown",
            "markdown": {"title": "聚途平台测试", "text": msg},
        }
    else:
        raise ValueError(f"不支持的类型: {msg_type}")

    at = {}
    if at_mobiles:
        at["atMobiles"] = at_mobiles
    if at_all:
        at["isAtAll"] = True
    if at:
        payload["at"] = at
        if msg_type == "text":
            # 文本消息必须在正文里显式带 @手机号 才能真被 @ 到
            for m in at_mobiles:
                if f"@{m}" not in payload["text"]["content"]:
                    payload["text"]["content"] += f" @{m}"
    return payload


def send(url: str, payload: dict, timeout: int = 10) -> tuple[int, dict]:
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        headers={"Content-Type": "application/json; charset=utf-8"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read().decode("utf-8", "ignore")
            return resp.status, json.loads(body) if body.strip().startswith("{") else {"raw": body}
    except urllib.error.HTTPError as e:
        return e.code, {"raw": e.read().decode("utf-8", "ignore")}
    except urllib.error.URLError as e:
        return -1, {"raw": f"网络不可达：{e.reason}（检查代理 / 防火墙 / 是否需要连外网）"}
    except TimeoutError:
        return -1, {"raw": f"请求超时（{timeout}s），出口网络不通"}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="钉钉机器人加签推送测试")
    parser.add_argument("--webhook", default=DEFAULT_WEBHOOK, help="机器人 webhook 全地址（含 access_token）")
    parser.add_argument("--secret", default=DEFAULT_SECRET, help="加签密钥，SEC 开头；没有就留空")
    parser.add_argument("--msg", default=None, help="消息内容；不传则用默认测试文本")
    parser.add_argument("--type", default="text", choices=["text", "markdown"], help="消息类型，默认 text")
    parser.add_argument("--at-all", action="store_true", help="@所有人")
    parser.add_argument("--at", default="", help="要 @ 的手机号，逗号分隔")
    parser.add_argument("--timeout", type=int, default=10, help="超时秒数，默认 10")
    parser.add_argument("--dry-run", action="store_true", help="只打印签名后的 URL，不真正发送")
    args = parser.parse_args(argv)

    if not args.webhook:
        print("[ERROR] 没有 webhook。用 --webhook 传入，或设置环境变量 DINGTALK_WEBHOOK", file=sys.stderr)
        return 2

    msg = args.msg
    if not msg:
        msg = (
            "【聚途平台】钉钉机器人连通性测试\n"
            f"发送时间：{time.strftime('%Y-%m-%d %H:%M:%S')}\n"
            "如果你在群里看到这条消息，说明平台到钉钉的推送通道是通的。"
        )

    at_mobiles = [m.strip() for m in args.at.split(",") if m.strip()]
    try:
        payload = build_payload(msg, args.type, args.at_all, at_mobiles)
    except ValueError as e:
        print(f"[ERROR] {e}", file=sys.stderr)
        return 2

    url = build_url(args.webhook, args.secret)

    print("=" * 64)
    print("目标地址 :", mask(url))
    print("加签方式 :", "已加签（HmacSHA256）" if args.secret else "未加签")
    print("消息类型 :", args.type)
    print("=" * 64)
    print("请求体   :", json.dumps(payload, ensure_ascii=False, indent=2))

    if args.dry_run:
        print("\n[dry-run] 签名后的完整 URL（只用于排查，含临时 timestamp/sign）：")
        print(url)
        return 0

    print("\n正在发送 ...")
    status, result = send(url, payload, args.timeout)
    print(f"HTTP 状态 : {status}")
    print("钉钉返回 :", json.dumps(result, ensure_ascii=False))

    errcode = result.get("errcode")
    if errcode == 0:
        print("\n[成功] 消息已送达钉钉，去群里看一眼。")
        return 0

    hint = ERRCODE_HINT.get(errcode, "未收录的错误码，按返回的 errmsg 排查")
    print(f"\n[失败] errcode={errcode}  errmsg={result.get('errmsg', '')}")
    print(f"        可能原因：{hint}")
    if errcode == 310000:
        print("        排查顺序：① secret 是否和本机器人配对 ② 消息里是否含关键词")
        print("                  ③ 本机出口 IP 是否在机器人白名单 ④ 机器是否时钟不准（timestamp 偏移 >1h 会拒）")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
