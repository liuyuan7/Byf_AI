#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
钉钉真实发送 · 一键交互版（零依赖）

目的：拿到凭证后 30 秒内确认「平台能不能真的往群里发出消息」。

直接运行，按提示粘贴两串东西即可：
    python dingtalk_send.py

脚本会自动处理这些常见的粘贴问题（踩过的人很多）：
    - webhook 前后带空格、换行、引号、中文引号
    - secret 少了 "SEC" 前缀
    - webhook 里混进了 timestamp / sign 参数（从文档里复制签名 URL 的典型情况）
    - 凭证里混入全角字符

发送失败时会自动做一次「不带加签」的对比探测，直接告诉你到底卡在哪：
    - 不带签能通 -> 机器人安全设置不是加签，或 secret 不匹配
    - 不带签也不通 -> 是关键词 或 IP 白名单的问题

其他用法：
    python dingtalk_send.py --webhook "https://..." --secret "SEC..."   # 直接传参，不交互
    python dingtalk_send.py --save      # 成功后把凭证存在本地，下次免粘贴
    python dingtalk_send.py --reset     # 忘掉已保存的凭证
"""

from __future__ import annotations

import argparse
import json
import os
import socket
import sys
import time
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dingtalk_push_test import ERRCODE_HINT, build_payload, build_url, mask, send  # noqa: E402

CONF_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "dingtalk.local.json")

WRAP_CHARS = " \t\r\n\"'`“”‘’《》<>「」『』"


# ---------------------------------------------------------------- 凭证清洗

def clean_webhook(raw: str) -> str:
    s = raw.strip().strip(WRAP_CHARS)
    # 从文档里复制可能带前缀，从 http 开始截断
    idx = s.find("http")
    if idx > 0:
        s = s[idx:]
    s = s.rstrip(WRAP_CHARS + "&")
    # 去掉混进来的 timestamp / sign，避免和时间戳错位导致签名失败
    parts = urlsplit(s)
    if parts.query:
        kept = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True)
                if k not in ("timestamp", "sign")]
        s = urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(kept), parts.fragment))
    return s


def clean_secret(raw: str) -> str:
    s = raw.strip().strip(WRAP_CHARS).replace(" ", "").replace("\n", "")
    if not s:
        return ""
    # 全角转半角（粘贴时输入法没切回来很常见）
    trans = str.maketrans("ＳＥＣ", "SEC")
    s = s.translate(trans)
    if not s.upper().startswith("SEC"):
        s = "SEC" + s
    return s


def check_webhook(url: str) -> tuple[bool, str]:
    if not url:
        return False, "内容为空"
    if not url.startswith("https://oapi.dingtalk.com/robot/send"):
        # 允许自定义域名/代理，但提示一下
        if not url.startswith("http"):
            return False, "不是合法网址，应以 https:// 开头"
    if "access_token=" not in url:
        return False, "缺少 access_token 参数，请复制机器人完整的 Webhook 地址"
    token = url.split("access_token=", 1)[1].split("&")[0]
    if len(token) < 40:
        return False, f"access_token 只有 {len(token)} 位，明显不完整，请重新复制"
    return True, f"access_token {len(token)} 位"


def check_secret(sec: str) -> tuple[bool, str]:
    if not sec:
        return True, "未提供（机器人若用加签必须填）"
    if len(sec) < 40:
        return False, f"加签密钥只有 {len(sec)} 位，SEC 开头的完整密钥是 67 位，请重新复制"
    return True, f"{sec[:6]}***{sec[-4:]}（{len(sec)} 位）"


# ---------------------------------------------------------------- 本地保存

def load_conf() -> dict:
    if not os.path.exists(CONF_PATH):
        return {}
    try:
        with open(CONF_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:  # noqa: BLE001
        return {}


def save_conf(webhook: str, secret: str) -> None:
    with open(CONF_PATH, "w", encoding="utf-8") as f:
        json.dump({"webhook": webhook, "secret": secret,
                   "saved_at": time.strftime("%Y-%m-%d %H:%M:%S")}, f, ensure_ascii=False, indent=2)


# ---------------------------------------------------------------- 输出

def line(ch: str = "-", n: int = 66) -> None:
    print(ch * n)


def banner() -> None:
    line("=")
    print("  聚途平台 · 钉钉群消息发送测试")
    line("=")
    print("  需要两样东西（从钉钉群机器人设置里拿）：")
    print("    1) Webhook 地址   形如 https://oapi.dingtalk.com/robot/send?access_token=xxxx")
    print("    2) 加签密钥       SEC 开头，67 位")
    print("  粘贴时带不带引号、有多余空格都没关系，脚本会自动清掉。")
    line()


def ask(prompt: str, default: str = "") -> str:
    tip = f"（直接回车用 {mask(default)}）" if default else ""
    try:
        val = input(f"{prompt}{tip}: ")
    except EOFError:
        return default
    val = val.strip()
    return val if val else default


# ---------------------------------------------------------------- 主流程

def do_send(webhook: str, secret: str, msg: str, msg_type: str, at_all: bool,
            at_mobiles: list[str], timeout: int) -> tuple[int, dict]:
    payload = build_payload(msg, msg_type, at_all, at_mobiles)
    url = build_url(webhook, secret or None)
    return send(url, payload, timeout)


def explain_failure(errcode, errmsg: str, had_secret: bool) -> None:
    print()
    hint = ERRCODE_HINT.get(errcode, "按上面的 errmsg 排查")
    print(f"  可能原因：{hint}")
    if errcode == 310000:
        print("  逐条对照（按出现概率排序）：")
        print("    1. 机器人「安全设置」勾的是加签，但密钥不是这个机器人的")
        print("    2. 机器人勾的是「自定义关键词」，消息正文里必须含着那个词")
        print("    3. 机器人勾了「IP 地址段」，本机出口 IP 不在名单里")
        if had_secret:
            print("    4. 本机时钟偏差超过 1 小时也会报这个错")
            print()
            print("  -> 下面自动做一次「不带加签」的对比发送，用来定位到底是哪一条")


def probe_without_sign(webhook: str, msg: str, timeout: int) -> dict:
    print("  [探测] 用不带加签的方式再发一次 ...")
    status, result = do_send(webhook, "", msg + "（无签探测）", "text", False, [], timeout)
    print(f"  [探测] HTTP {status}，返回 {json.dumps(result, ensure_ascii=False)}")
    return result


def conclude(errcode_no_sign) -> None:
    print()
    line("=")
    if errcode_no_sign == 0:
        print("  结论：不带加签能发出去 -> 机器人安全设置不是「加签」，或加签密钥填错了。")
        print("        处理：a) 把 secret 留空直接发；或 b) 回机器人设置改成加签，重新复制密钥。")
    else:
        print("  结论：带签不带签都被拒 -> 不是签名问题，是「关键词」或「IP 白名单」在拦。")
        print("        处理：进机器人设置，看安全设置勾的是哪一项；")
        print("              - 关键词：把那个词加进消息正文里再试")
        print("              - IP 白名单：把本机出口 IP 加进去（可以先发「我的IP」给机器人查）")
    line("=")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="钉钉真实发送测试")
    parser.add_argument("--webhook", default="")
    parser.add_argument("--secret", default="")
    parser.add_argument("--msg", default="")
    parser.add_argument("--type", default="text", choices=["text", "markdown"])
    parser.add_argument("--at-all", action="store_true")
    parser.add_argument("--at", default="")
    parser.add_argument("--timeout", type=int, default=10)
    parser.add_argument("--save", action="store_true", help="成功后把凭证存到 dingtalk.local.json")
    parser.add_argument("--reset", action="store_true", help="删除已保存的凭证")
    parser.add_argument("--no-probe", action="store_true", help="失败时不自动做无签探测")
    args = parser.parse_args(argv)

    if args.reset:
        if os.path.exists(CONF_PATH):
            os.remove(CONF_PATH)
            print("已删除本地保存的凭证。")
        else:
            print("本地没有保存过凭证。")
        return 0

    saved = load_conf()
    webhook_raw = args.webhook or saved.get("webhook", "")
    secret_raw = args.secret or saved.get("secret", "")

    interactive = not args.webhook
    if interactive:
        if saved.get("webhook"):
            print(f"已读取本地保存的凭证（{saved.get('saved_at', '')}）：{mask(saved.get('webhook', ''))}")
            webhook_raw = ask("1) Webhook（回车沿用）", saved.get("webhook", ""))
            secret_raw = ask("2) 加签密钥（回车沿用）", saved.get("secret", ""))
        else:
            banner()
            webhook_raw = ask("1) 粘贴 Webhook 地址")
            secret_raw = ask("2) 粘贴加签密钥（没有就回车跳过）")

    webhook = clean_webhook(webhook_raw)
    secret = clean_secret(secret_raw)

    print()
    line()
    print(f"[1/4] 凭证清洗   {mask(webhook)}")
    ok_w, info_w = check_webhook(webhook)
    print(f"[2/4] 格式校验   {'通过' if ok_w else '不通过'}：{info_w}")
    if not ok_w:
        return 2
    ok_s, info_s = check_secret(secret)
    print(f"      加签密钥   {'通过' if ok_s else '不通过'}：{info_s}")
    if not ok_s:
        print("\n提示：拿不准就回钉钉机器人设置页重新复制一次，密钥只显示一次。")
        return 2

    msg = args.msg or (
        f"【聚途平台】发送测试 {time.strftime('%Y-%m-%d %H:%M:%S')}\n"
        f"发送机器：{socket.gethostname()}\n"
        "如果你在群里看到这条消息，说明平台到钉钉的推送是通的。"
    )
    at_mobiles = [m.strip() for m in args.at.split(",") if m.strip()]

    print(f"[3/4] 消息内容   {msg.splitlines()[0]}")
    print("[4/4] 发送 ...")
    status, result = do_send(webhook, secret, msg, args.type, args.at_all, at_mobiles, args.timeout)

    print()
    line()
    print(f"HTTP 状态：{status}")
    print(f"钉钉返回：{json.dumps(result, ensure_ascii=False)}")
    errcode = result.get("errcode")

    if errcode == 0:
        line("=")
        print("  成功：消息已经发到群里了，切到钉钉看一眼。")
        print(f"  本次返回：errcode=0，errmsg={result.get('errmsg', 'ok')}")
        line("=")
        if args.save or (interactive and ask_bool("把凭证存在本地，下次免粘贴？", True)):
            save_conf(webhook, secret)
            print(f"  已保存到 {os.path.basename(CONF_PATH)}（下次直接 python dingtalk_send.py 即可）")
            print("  用完想清掉：python dingtalk_send.py --reset")
        return 0

    print()
    line("!")
    print(f"  失败：errcode={errcode}  errmsg={result.get('errmsg', '')}")
    line("!")
    explain_failure(errcode, result.get("errmsg", ""), bool(secret))

    if errcode == 310000 and secret and not args.no_probe:
        probe = probe_without_sign(webhook, msg, args.timeout)
        conclude(probe.get("errcode"))
    return 1


def ask_bool(prompt: str, default: bool = True) -> bool:
    try:
        v = input(f"{prompt} [{'Y/n' if default else 'y/N'}]: ").strip().lower()
    except EOFError:
        return False
    if not v:
        return default
    return v in ("y", "yes", "是", "1")


if __name__ == "__main__":
    raise SystemExit(main())
