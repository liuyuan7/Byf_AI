#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
聚途平台 · 钉钉通知服务（企业内部应用 / 工作通知）

零第三方依赖，可直接在 Django 里用，也可脱离框架单独跑。

设计要点
    1. token 缓存：默认进程内缓存，Django 下传入 cache 参数即可共用 Redis，
       避免多 worker 各自取 token 触发限流。
    2. 重试有选择性：只对限流 / 系统繁忙 / 网络错误退避重试，
       权限类错误立即抛出（重试没有意义，只会把问题拖成超时）。
    3. 批量自动分批：钉钉单次最多 100 个 userid，超过自动切块。
    4. 发送与送达分离：asyncsend_v2 返回 0 只代表受理；
       要确认真的送到，用 query_result(task_id) 回查。

最小用法
    from notify import send_text

    send_text(["032866516257674132"], "有 1 单采购待审批")

Django 里的用法
    from django.core.cache import cache
    from notify import DingTalkNotifier, NotifyConfig

    notifier = DingTalkNotifier(NotifyConfig.from_db(cfg_row), cache=cache)
    task_id = notifier.send_card(
        user_ids, title="有 1 单采购待处理",
        markdown="**合同号**：BYF-2026-001",
        link="https://jutu.example.com/purchase/123",
    )

异常
    try:
        send_text(userids, "...")
    except NotifyError as e:
        e.kind        # permission / token / network / limit / other
        e.code        # 钉钉 errcode 或 local
        e.apply_url   # 权限类错误时，钉钉给的申请链接
"""

from __future__ import annotations

import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request

BASE = "https://oapi.dingtalk.com"
MAX_BATCH = 100          # 钉钉单次工作通知的 userid 上限
TOKEN_TTL = 7000         # token 有效期 7200s，提前 200s 过期
RETRY_DELAYS = (1, 5, 30)

# --------------------------------------------------------------------------
# 默认凭证（开发/测试环境直连用）
#   覆盖优先级：系统环境变量 > 这里的默认值。生产环境请改用 NotifyConfig.from_db()
#   从数据库 sys_notify_channel 读，或用环境变量注入，不要把密钥提交到公共仓库。
# --------------------------------------------------------------------------
DEFAULT_CLIENT_ID = "dingjzpool2phq46dm94"
DEFAULT_CLIENT_SECRET = "KAPcBoFkWlckNAw8qm8zwPN41YN0WBWzqTmUEGJ4UZhTxzTx4Vc47H0uGM4fmJ8V"
DEFAULT_AGENT_ID = 5136179714
DEFAULT_TO_MOBILE = "13828796254"

# --------------------------------------------------------------------------
# 默认消息文案（测试/诊断脚本用）
#   可用的占位符：{time} 当前时间、{agent_id} 应用 AgentId
#   业务消息不要写死在这里，调用时用 send_text / send_card 传入。
# --------------------------------------------------------------------------
DEFAULT_MSG_TITLE = "聚途平台通知"
DEFAULT_MSG_CONTENT = (
    "【BYF·聚途平台】消息通知\n"
    "时间：{time}\n"
    "AgentId：{agent_id}\n"
    "请处理质检单"
)

WRAP = " \t\r\n\"'`“”‘’《》<>「」『』"

ERRCODE_HINT = {
    0: "成功",
    -1: "系统繁忙",
    88: "触发限流",
    400: "请求参数错误",
    40001: "access_token 无效",
    40014: "access_token 不合法",
    42001: "access_token 已过期",
    33012: "userid 不存在，或该员工不在应用可见范围内",
    40089: "无权限调用该接口",
    60011: "无权限访问，通常是应用未发布，或接收人不在应用可见范围内",
    60020: "访问 IP 不在应用的服务器出口 IP 白名单里",
    90018: "参数错误",
    40096: "Client ID 或 Client Secret 不合法",
}

# 值得重试的：限流、系统繁忙、网络层
RETRYABLE_CODES = {-1, 88, "NETWORK", "TIMEOUT"}

SUBCODE_RE = re.compile(r"subcode=(\d+)")
SCOPE_RE = re.compile(r"\[(qyapi_[a-z0-9_]+)\]")
APPLY_RE = re.compile(
    r"https://open-dev\.dingtalk\.com/appscope/apply\?content=[^\s,)]+"
    r"|https://open-dev\.dingtalk\.com/\S+?(?=,|\s|$)"
)


# --------------------------------------------------------------------------
# 异常
# --------------------------------------------------------------------------

class NotifyError(Exception):
    """钉钉通知失败。kind 用来区分该重试还是该改配置。"""

    def __init__(self, code, msg: str, kind: str = "other", apply_url: str = ""):
        self.code = code
        self.msg = msg or ""
        self.kind = kind
        self.apply_url = apply_url
        super().__init__(f"[{kind}] errcode={code} {msg}")

    @property
    def human(self) -> str:
        return explain(self.code, self.msg)


def _kind_of(code, msg: str) -> str:
    text = msg or ""
    if "开通所需的权限" in text or "requiredScopes" in text:
        return "permission"
    if code in (40089, 60011, 60020):
        return "permission"
    if code in (40001, 40014, 42001, 40096):
        return "token"
    if code in ("NETWORK", "TIMEOUT"):
        return "network"
    if code == 88:
        return "limit"
    return "other"


def explain(code, msg: str) -> str:
    """把钉钉的错误翻成人话，优先看 errmsg 里的 subcode"""
    text = msg or ""
    if "开通所需的权限" in text or "requiredScopes" in text:
        m = SCOPE_RE.search(text)
        scope = f"（{m.group(1)}）" if m else ""
        return f"应用未开通该接口权限{scope}，需要申请并等管理员同意"
    m = SUBCODE_RE.search(text)
    if m:
        sub = int(m.group(1))
        if sub in ERRCODE_HINT:
            return f"{ERRCODE_HINT[sub]}（subcode={sub}）"
    return ERRCODE_HINT.get(code, "未知错误")


def extract_apply_url(msg: str) -> str:
    m = APPLY_RE.search(msg or "")
    return m.group(0) if m else ""


# --------------------------------------------------------------------------
# 配置
# --------------------------------------------------------------------------

def load_env_file(path: str) -> dict:
    """读 KEY=VALUE 配置，# 为注释，容忍 export 前缀与引号"""
    if not path or not os.path.exists(path):
        return {}
    data: dict[str, str] = {}
    with open(path, "r", encoding="utf-8-sig") as f:
        for raw in f:
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, _, v = line.partition("=")
            k = k.strip()
            if k.lower().startswith("export "):
                k = k[7:].strip()
            data[k] = v.strip().strip(WRAP)
    return data


def mask_val(key: str, v: str) -> str:
    if not v:
        return "(空)"
    if "SECRET" in key.upper():
        return v[:4] + "*" * 8 + v[-4:] if len(v) > 12 else "***"
    if "MOBILE" in key.upper() and len(v) == 11:
        return v[:3] + "****" + v[-4:]
    return v


class NotifyConfig:
    """一份应用凭据。生产环境从数据库读，开发/测试用 notify.py 内置默认值。"""

    def __init__(self, client_id: str, client_secret: str, agent_id: int | str,
                 default_mobiles: str = ""):
        cid = (client_id or "").strip().strip(WRAP)
        if not cid:
            raise NotifyError("local", "Client ID 为空", "permission")
        try:
            aid = int(str(agent_id).strip().replace(" ", ""))
        except (TypeError, ValueError):
            raise NotifyError("local", f"AgentId 必须是纯数字，收到 {agent_id!r}", "permission")
        self.client_id = cid
        self.client_secret = (client_secret or "").strip().strip(WRAP)
        self.agent_id = aid
        self.default_mobiles = default_mobiles

    @classmethod
    def from_env(cls, env_file: str | None = None) -> "NotifyConfig":
        """组装配置：系统环境变量 > env 文件（可选）> notify.py 内置默认值"""
        cfg = load_env_file(env_file) if env_file else {}

        def get(k, d=""):
            return os.environ.get(k) or cfg.get(k) or d

        return cls(
            client_id=get("DINGTALK_CLIENT_ID", DEFAULT_CLIENT_ID),
            client_secret=get("DINGTALK_CLIENT_SECRET", DEFAULT_CLIENT_SECRET),
            agent_id=get("DINGTALK_AGENT_ID", DEFAULT_AGENT_ID),
            default_mobiles=get("DINGTALK_TO_MOBILE", DEFAULT_TO_MOBILE),
        )

    @classmethod
    def from_db(cls, row) -> "NotifyConfig":
        """适配 sys_notify_channel 一行（dict 或对象都行）"""
        def pick(name):
            return row.get(name, "") if isinstance(row, dict) else getattr(row, name, "")
        return cls(pick("app_key") or pick("client_id"),
                   pick("app_secret") or pick("client_secret"),
                   pick("agent_id"))

    def __repr__(self):
        return f"NotifyConfig(client_id={self.client_id[:8]}***, agent_id={self.agent_id})"


# --------------------------------------------------------------------------
# HTTP
# --------------------------------------------------------------------------

def http_json(url: str, payload: dict | None = None, timeout: int = 10) -> dict:
    if payload is None:
        req = urllib.request.Request(url, method="GET")
    else:
        req = urllib.request.Request(
            url,
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={"Content-Type": "application/json; charset=utf-8"},
            method="POST",
        )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read().decode("utf-8", "ignore")
        return json.loads(body) if body.strip().startswith("{") else {"errcode": -2, "errmsg": body}
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "ignore")
        try:
            return json.loads(body)
        except json.JSONDecodeError:
            return {"errcode": e.code, "errmsg": body[:200]}
    except urllib.error.URLError as e:
        return {"errcode": "NETWORK", "errmsg": str(getattr(e, "reason", e))}
    except TimeoutError:
        return {"errcode": "TIMEOUT", "errmsg": f"请求超时（{timeout}s）"}


# --------------------------------------------------------------------------
# token 缓存
# --------------------------------------------------------------------------

class MemoryCache:
    """进程内缓存。Django 部署换 django.core.cache.cache（Redis 后端）即可共用。"""

    def __init__(self):
        self._d: dict[str, tuple[float, str]] = {}

    def get(self, key):
        item = self._d.get(key)
        if not item:
            return None
        expire_at, val = item
        if time.time() > expire_at:
            self._d.pop(key, None)
            return None
        return val

    def set(self, key, val, ttl):
        self._d[key] = (time.time() + ttl, val)


# --------------------------------------------------------------------------
# 主体
# --------------------------------------------------------------------------

class DingTalkNotifier:

    def __init__(self, config: NotifyConfig, cache=None, timeout: int = 10,
                 max_retry: int = 3, logger=None):
        self.cfg = config
        self.cache = cache or MemoryCache()
        self.timeout = timeout
        self.max_retry = max_retry
        self.log = logger
        self._userid_cache: dict[str, str] = {}

    # ---- 内部 ----
    def _info(self, msg: str):
        if self.log:
            self.log.info(msg)

    def _sleep_retry(self, attempt: int):
        delay = RETRY_DELAYS[min(attempt, len(RETRY_DELAYS) - 1)]
        self._info(f"钉钉接口返回可重试错误，{delay}s 后重试（第 {attempt + 1} 次）")
        time.sleep(delay)

    def _call(self, url: str, payload: dict | None = None, what: str = "接口") -> dict:
        """统一调用 + 有选择地重试"""
        last = None
        for attempt in range(self.max_retry):
            r = http_json(url, payload, self.timeout)
            code = r.get("errcode")
            if code in (0, 0.0):
                return r
            last = r
            msg = r.get("errmsg", "")
            if code in RETRYABLE_CODES and "开通所需的权限" not in msg:
                if attempt < self.max_retry - 1:
                    self._sleep_retry(attempt)
                    continue
            raise NotifyError(code, msg, _kind_of(code, msg), extract_apply_url(msg))
        code = last.get("errcode") if last else -2
        msg = last.get("errmsg", "") if last else "未知"
        raise NotifyError(code, msg, _kind_of(code, msg), extract_apply_url(msg))

    # ---- token ----
    def token(self, force: bool = False) -> str:
        key = f"dingtalk:token:{self.cfg.client_id}"
        if not force:
            cached = self.cache.get(key)
            if cached:
                return cached
        url = f"{BASE}/gettoken?" + urllib.parse.urlencode(
            {"appkey": self.cfg.client_id, "appsecret": self.cfg.client_secret}
        )
        r = self._call(url, None, "gettoken")
        tk = r.get("access_token")
        if not tk:
            raise NotifyError(-2, f"gettoken 未返回 access_token: {r}", "token")
        ttl = min(TOKEN_TTL, int(r.get("expires_in", 7200)) - 200)
        self.cache.set(key, tk, max(ttl, 60))
        return tk

    # ---- userid ----
    def to_userid(self, mobile: str) -> str | None:
        """手机号换 userid，换不到返回 None（同时缓存，避免重复调用）"""
        mobile = (mobile or "").strip()
        if not mobile:
            return None
        if mobile in self._userid_cache:
            return self._userid_cache[mobile]
        r = http_json(
            f"{BASE}/topapi/v2/user/getbymobile?access_token={self.token()}",
            {"mobile": mobile}, self.timeout,
        )
        if r.get("errcode") == 0:
            uid = (r.get("result") or {}).get("userid")
            if uid:
                self._userid_cache[mobile] = uid
                return uid
            return None
        code = r.get("errcode")
        msg = r.get("errmsg", "")
        raise NotifyError(code, msg, _kind_of(code, msg), extract_apply_url(msg))

    def to_userids(self, mobiles) -> tuple[list[str], dict[str, str]]:
        """批量转换，返回 (成功的 userid 列表, {手机号: 失败原因})"""
        ok, failed = [], {}
        for m in mobiles:
            try:
                uid = self.to_userid(m)
                if uid:
                    ok.append(uid)
                else:
                    failed[m] = "该手机号查不到成员，可能不在本企业通讯录"
            except NotifyError as e:
                failed[m] = e.human
        return ok, failed

    # ---- 发送 ----
    def send(self, userids, msg: dict, agent_id: int | None = None) -> list[int]:
        """底层发送。userids 超过 100 自动分批，返回每批的 task_id。"""
        if isinstance(userids, str):
            userids = [userids]
        userids = [u for u in (userids or []) if u]
        if not userids:
            raise NotifyError("local", "userid 列表为空", "other")

        aid = agent_id or self.cfg.agent_id
        task_ids = []
        for i in range(0, len(userids), MAX_BATCH):
            chunk = userids[i:i + MAX_BATCH]
            payload = {"agent_id": aid, "userid_list": ",".join(chunk), "msg": msg}
            r = self._call(
                f"{BASE}/topapi/message/corpconversation/asyncsend_v2?access_token={self.token()}",
                payload, "asyncsend_v2",
            )
            tid = r.get("task_id")
            task_ids.append(tid)
            self._info(f"工作通知已受理 task_id={tid}，本次 {len(chunk)} 人")
        return task_ids

    def send_text(self, userids, content: str, agent_id: int | None = None) -> list[int]:
        return self.send(userids, {"msgtype": "text", "text": {"content": content}}, agent_id)

    def send_card(self, userids, title: str, markdown: str, link: str = "",
                  button: str = "去处理", agent_id: int | None = None) -> list[int]:
        """ActionCard：带一个跳转按钮，适合「待审批」「待领取」这类要人动手的通知"""
        if not link:
            raise NotifyError("local", "ActionCard 必须给 link", "other")
        return self.send(userids, {
            "msgtype": "action_card",
            "action_card": {
                "title": title,
                "markdown": markdown,
                "single_title": button,
                "single_url": link,
            },
        }, agent_id)

    def send_markdown_link(self, userids, title: str, markdown: str, link: str,
                           agent_id: int | None = None) -> list[int]:
        """整体可点击的 Markdown 卡片（没有按钮，点正文跳转）"""
        return self.send(userids, {
            "msgtype": "markdown",
            "markdown": {"title": title, "text": f"[{title}]({link})\n\n{markdown}"},
        }, agent_id)

    # ---- 送达回查 ----
    def query_result(self, task_id: int, agent_id: int | None = None) -> dict:
        """查实际送达情况。返回 send_result，里面有 failed / invalid / unread 名单"""
        r = self._call(
            f"{BASE}/topapi/message/corpconversation/getsendresult?access_token={self.token()}",
            {"agent_id": agent_id or self.cfg.agent_id, "task_id": task_id}, "getsendresult",
        )
        return r.get("send_result", {})

    def is_delivered(self, task_id: int, agent_id: int | None = None) -> bool:
        """至少送达一人、且没有失败，就算送达"""
        res = self.query_result(task_id, agent_id)
        failed = res.get("failed_user_id_list") or []
        invalid = res.get("invalid_user_id_list") or []
        read = res.get("read_user_id_list") or []
        unread = res.get("unread_user_id_list") or []
        return bool(read or unread) and not failed and not invalid


# --------------------------------------------------------------------------
# 模块级便捷入口（懒加载单例，适合脚本/一次性调用）
# --------------------------------------------------------------------------

_default: DingTalkNotifier | None = None


def configure(config: NotifyConfig | None = None, env_file: str | None = None,
              cache=None, logger=None) -> DingTalkNotifier:
    global _default
    cfg = config or NotifyConfig.from_env(env_file)
    _default = DingTalkNotifier(cfg, cache=cache, logger=logger)
    return _default


def notifier() -> DingTalkNotifier:
    global _default
    if _default is None:
        _default = DingTalkNotifier(NotifyConfig.from_env())
    return _default


def send_text(userids, content: str) -> list[int]:
    return notifier().send_text(userids, content)


def send_card(userids, title: str, markdown: str, link: str, button: str = "去处理") -> list[int]:
    return notifier().send_card(userids, title, markdown, link, button)


def send_to_mobiles(mobiles, content: str) -> tuple[list[int], dict]:
    """手机号直达：先换 userid 再发，返回 (task_ids, 未发出的手机号及原因)"""
    n = notifier()
    uids, failed = n.to_userids(mobiles if isinstance(mobiles, (list, tuple)) else [mobiles])
    if not uids:
        return [], failed
    return n.send_text(uids, content), failed
