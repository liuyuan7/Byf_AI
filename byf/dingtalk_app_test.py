#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
钉钉企业内部应用 · 连通性测试（诊断用）

业务代码请用 notify.py；这个脚本是给人用的：一步步打印，出错直接告诉你该点哪里。

配置已内置在 notify.py 里（可用同名系统环境变量覆盖），直接运行即可：
    python dingtalk_app_test.py

常用参数：
    --show-config        只看读到了什么配置，不发消息
    --my-ip              查本机公网出口 IP（填白名单用）
    --to 13800138000     临时指定接收人（覆盖配置文件）
    --type action_card   发带按钮的卡片
    --no-check           跳过送达回查
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from notify import (  # noqa: E402
    NotifyConfig, NotifyError, DingTalkNotifier, mask_val,
    DEFAULT_CLIENT_ID, DEFAULT_CLIENT_SECRET, DEFAULT_AGENT_ID, DEFAULT_TO_MOBILE,
    DEFAULT_MSG_TITLE, DEFAULT_MSG_CONTENT,
)


def my_ip() -> int:
    for url in ("https://api.ipify.org?format=json", "https://myip.ipip.net/json", "https://ifconfig.me/ip"):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "curl/8"})
            with urllib.request.urlopen(req, timeout=8) as r:
                body = r.read().decode("utf-8", "ignore").strip()
            if body.startswith("{"):
                data = json.loads(body)
                ip = data.get("ip") or (data.get("data") or {}).get("ip")
            else:
                ip = body.split()[0]
            if ip:
                print()
                print("=" * 62)
                print(f"  本机公网出口 IP：{ip}")
                print("=" * 62)
                print("  两处白名单都要加这个 IP，缺一处就会报 60020：")
                print("    1) 应用详情 → 开发配置 → 服务器出口 IP 白名单")
                print("    2) 应用详情 → 消息推送 / 机器人 → IP 白名单")
                return 0
        except Exception:  # noqa: BLE001
            continue
    print("[WARN] 查 IP 的服务都没通，手动百度「IP」看，或问网络管理员")
    return 1


def ask(prompt: str, default: str = "") -> str:
    try:
        v = input(f"{prompt}{'（回车沿用 ' + default + '）' if default else ''}: ")
    except EOFError:
        return default
    return v.strip() or default


def fail(e: NotifyError, indent: str = "      ") -> None:
    print(f"{indent}失败：errcode={e.code}  kind={e.kind}")
    print(f"{indent}原因：{e.human}")
    if e.apply_url:
        print(f"{indent}一键申请权限：{e.apply_url}")
    if e.kind == "permission" and "60020" in str(e.msg):
        print(f"{indent}处理：python dingtalk_app_test.py --my-ip 拿到出口 IP，两处白名单都加上")
    if e.kind == "token":
        print(f"{indent}处理：检查 Client Secret 是否复制完整、有无多余空格、是否与 Client ID 同属一个应用")


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="钉钉企业内部应用 · 工作通知连通性测试")
    p.add_argument("--client-id", default=os.getenv("DINGTALK_CLIENT_ID", DEFAULT_CLIENT_ID))
    p.add_argument("--client-secret", default=os.getenv("DINGTALK_CLIENT_SECRET", DEFAULT_CLIENT_SECRET))
    p.add_argument("--agent-id", default=os.getenv("DINGTALK_AGENT_ID", str(DEFAULT_AGENT_ID)))
    p.add_argument("--to", default=os.getenv("DINGTALK_TO_MOBILE", DEFAULT_TO_MOBILE), help="手机号，逗号分隔")
    p.add_argument("--userid", default=os.getenv("DINGTALK_USERID", ""), help="直接给 userid，跳过手机号转换")
    p.add_argument("--msg", default="", help="消息正文（留空则用 notify.py 里的 DEFAULT_MSG_CONTENT）")
    p.add_argument("--type", default="text", choices=["text", "action_card"])
    p.add_argument("--title", default=DEFAULT_MSG_TITLE)
    p.add_argument("--link", default="", help="action_card 的跳转链接")
    p.add_argument("--timeout", type=int, default=10)
    p.add_argument("--my-ip", action="store_true", help="只查出口 IP")
    p.add_argument("--show-config", action="store_true", help="只看配置，不发消息")
    p.add_argument("--no-check", action="store_true", help="跳过送达回查")
    args = p.parse_args(argv)

    if args.my_ip:
        return my_ip()

    if args.show_config:
        print("配置来源：notify.py 内置默认值（同名系统环境变量可覆盖）")
        shown = {
            "DINGTALK_CLIENT_ID": args.client_id,
            "DINGTALK_CLIENT_SECRET": args.client_secret,
            "DINGTALK_AGENT_ID": args.agent_id,
            "DINGTALK_TO_MOBILE": args.to,
            "DINGTALK_USERID": args.userid,
        }
        for k, v in shown.items():
            if v:
                print(f"  {k:<22} = {mask_val(k, v)}")
        print("\n优先级  ：命令行参数 > 系统环境变量 > notify.py 内置默认值")
        return 0

    cid, csec = args.client_id, args.client_secret
    aid, to_raw, uid_raw = args.agent_id, args.to, args.userid

    if not cid:
        print("=== 钉钉企业内部应用 · 工作通知测试 ===")
        print("凭证已内置在 notify.py，直接回车沿用即可")
        cid = ask("Client ID / AppKey", DEFAULT_CLIENT_ID)
        csec = ask("Client Secret / AppSecret", DEFAULT_CLIENT_SECRET)
        aid = ask("AgentId（纯数字）", str(DEFAULT_AGENT_ID))
        to_raw = ask("接收人手机号", DEFAULT_TO_MOBILE)

    try:
        cfg = NotifyConfig(cid, csec, aid, to_raw)
    except NotifyError as e:
        print(f"[ERROR] {e.human}", file=sys.stderr)
        return 2

    mobiles = [m.strip() for m in (to_raw or "").replace("，", ",").split(",") if m.strip()]
    userids = [u.strip() for u in (uid_raw or "").replace("，", ",").split(",") if u.strip()]

    if not userids and not mobiles:
        print("[ERROR] 没有接收人：DINGTALK_TO_MOBILE 是空的，或用 --to / --userid 指定", file=sys.stderr)
        return 2

    argv_list = argv if argv is not None else sys.argv[1:]
    explicit_cli = any(a.split("=")[0] == "--client-id" for a in argv_list)

    print()
    print("=" * 62)
    if explicit_cli:
        src = "命令行参数"
    elif os.getenv("DINGTALK_CLIENT_ID"):
        src = "系统环境变量"
    else:
        src = "notify.py 内置默认值"
    print(f"  配置来源 : {src}")
    print(f"  Client ID: {cfg.client_id[:8]}***")
    print(f"  AgentId  : {cfg.agent_id}")
    if userids:
        print(f"  接收人   : userid = {','.join(userids)}")
    else:
        print(f"  接收人   : {len(mobiles)} 人")
    print("=" * 62)

    n = DingTalkNotifier(cfg, timeout=args.timeout)

    # 1. token
    print("\n[1/4] 获取 access_token ...")
    try:
        tk = n.token()
    except NotifyError as e:
        fail(e)
        return 1
    print(f"      成功：{tk[:8]}...{tk[-4:]}（缓存 7000 秒；多进程部署要换成 Redis 共享）")

    # 2. userid
    if userids:
        print("\n[2/4] 使用指定的 userid，跳过手机号转换")
    else:
        print("\n[2/4] 手机号换 userid ...")
        for m in mobiles:
            try:
                uid = n.to_userid(m)
            except NotifyError as e:
                print(f"      {m[:3]}****{m[-4:]} 失败")
                fail(e, "        ")
                continue
            if uid:
                userids.append(uid)
                print(f"      {m[:3]}****{m[-4:]} -> {uid}")
            else:
                print(f"      {m[:3]}****{m[-4:]} 查不到成员，可能不在本企业通讯录")
        if not userids:
            print("\n[失败] 没拿到任何有效 userid，后面发不了。")
            return 1

    # 3. 发送
    text = args.msg
    if not text:
        text = DEFAULT_MSG_CONTENT.format(
            time=time.strftime("%Y-%m-%d %H:%M:%S"),
            agent_id=cfg.agent_id,
        )

    print(f"\n[3/4] 发送工作通知（{args.type}）...")
    try:
        if args.type == "action_card":
            task_ids = n.send_card(userids, args.title, text, args.link)
        else:
            task_ids = n.send_text(userids, text)
    except NotifyError as e:
        fail(e)
        return 1
    print(f"      已受理：task_id = {', '.join(str(t) for t in task_ids)}")

    # 4. 送达回查（返回 0 只代表受理，这一步才是真凭据）
    if args.no_check:
        print("\n[4/4] 已跳过送达回查")
        return 0

    print("\n[4/4] 回查送达情况 ...")
    time.sleep(2)
    ok_all = True
    for tid in task_ids:
        try:
            res = n.query_result(tid)
        except NotifyError as e:
            fail(e)
            return 1
        failed = res.get("failed_user_id_list") or []
        invalid = res.get("invalid_user_id_list") or []
        read = res.get("read_user_id_list") or []
        unread = res.get("unread_user_id_list") or []
        print(f"      task {tid}：已读 {len(read)} / 未读 {len(unread)} / 失败 {len(failed)} / 无效 {len(invalid)}")
        if failed or invalid or not (read or unread):
            ok_all = False
            if invalid:
                print(f"        无效 userid：{invalid}（人不存在或不在应用可见范围）")

    print()
    if ok_all:
        print("=" * 62)
        print("  成功：消息已真实送达")
        print("  打开钉钉 →「工作」页签 → 最新一条就是它")
        print("=" * 62)
        return 0

    print("!" * 62)
    print("  发送被受理，但送达核查有问题，看上面的名单")
    print("!" * 62)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
