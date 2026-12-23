#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
钉钉回调加解密 / 验签工具（纯标准库实现，无需 pip install）

钉钉（以及企业微信）的回调密文规则：
    1. 明文 = random(16字节) + msg_len(4字节大端) + msg(utf-8) + owner_key(企业corpId或应用AppKey)
    2. 用 PKCS7 填充，但分块大小是 **32 字节**（不是常见的 16，这点最容易踩坑）
    3. AES-256-CBC 加密，key = base64decode(encodingAesKey + "=")，iv = key 的前 16 字节
    4. 结果 base64 编码
    5. 签名 = sha1( 把 token / timestamp / nonce / encrypt 四个值字典序排序后拼接 )

自检：python dingtalk_crypto.py
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import os
import struct

# --------------------------------------------------------------------------
# 纯 Python AES-256（只实现 ECB 单块 + CBC，够用且不引入依赖）
# --------------------------------------------------------------------------

def _xtime(a: int) -> int:
    a <<= 1
    if a & 0x100:
        a ^= 0x11B
    return a & 0xFF


def _gmul(a: int, b: int) -> int:
    """GF(2^8) 乘法"""
    p = 0
    for _ in range(8):
        if b & 1:
            p ^= a
        b >>= 1
        a = _xtime(a)
    return p


def _gf_inv(a: int) -> int:
    if a == 0:
        return 0
    result, base, exp = 1, a, 254
    while exp:
        if exp & 1:
            result = _gmul(result, base)
        base = _gmul(base, base)
        exp >>= 1
    return result


def _rotl8(x: int, n: int) -> int:
    return ((x << n) | (x >> (8 - n))) & 0xFF


def _build_sbox():
    box = []
    for i in range(256):
        inv = _gf_inv(i)
        s = inv
        x = inv
        for _ in range(4):
            x = _rotl8(x, 1)
            s ^= x
        box.append(s ^ 0x63)
    return box


SBOX = _build_sbox()
INV_SBOX = [0] * 256
for _i, _v in enumerate(SBOX):
    INV_SBOX[_v] = _i


def _expand_key(key: bytes):
    """AES-256 密钥扩展，返回 60 个 4 字节字"""
    if len(key) != 32:
        raise ValueError("AES-256 需要 32 字节密钥")
    nk, nr = 8, 14
    w = [list(key[4 * i:4 * i + 4]) for i in range(nk)]
    rcon = 1
    for i in range(nk, 4 * (nr + 1)):
        temp = list(w[i - 1])
        if i % nk == 0:
            temp = temp[1:] + temp[:1]
            temp = [SBOX[b] for b in temp]
            temp[0] ^= rcon
            rcon = _xtime(rcon)
        elif i % nk == 4:
            temp = [SBOX[b] for b in temp]
        w.append([w[i - nk][j] ^ temp[j] for j in range(4)])
    return w


def _add_round_key(s, w, rnd):
    for c in range(4):
        for r in range(4):
            s[c * 4 + r] ^= w[rnd * 4 + c][r]


def _shift_rows(s):
    t = list(s)
    for r in range(1, 4):
        for c in range(4):
            s[c * 4 + r] = t[((c + r) % 4) * 4 + r]


def _inv_shift_rows(s):
    t = list(s)
    for r in range(1, 4):
        for c in range(4):
            s[c * 4 + r] = t[((c - r) % 4) * 4 + r]


def _mix_columns(s):
    for c in range(4):
        a = s[c * 4:c * 4 + 4]
        s[c * 4 + 0] = _gmul(a[0], 2) ^ _gmul(a[1], 3) ^ a[2] ^ a[3]
        s[c * 4 + 1] = a[0] ^ _gmul(a[1], 2) ^ _gmul(a[2], 3) ^ a[3]
        s[c * 4 + 2] = a[0] ^ a[1] ^ _gmul(a[2], 2) ^ _gmul(a[3], 3)
        s[c * 4 + 3] = _gmul(a[0], 3) ^ a[1] ^ a[2] ^ _gmul(a[3], 2)


def _inv_mix_columns(s):
    for c in range(4):
        a = s[c * 4:c * 4 + 4]
        s[c * 4 + 0] = _gmul(a[0], 14) ^ _gmul(a[1], 11) ^ _gmul(a[2], 13) ^ _gmul(a[3], 9)
        s[c * 4 + 1] = _gmul(a[0], 9) ^ _gmul(a[1], 14) ^ _gmul(a[2], 11) ^ _gmul(a[3], 13)
        s[c * 4 + 2] = _gmul(a[0], 13) ^ _gmul(a[1], 9) ^ _gmul(a[2], 14) ^ _gmul(a[3], 11)
        s[c * 4 + 3] = _gmul(a[0], 11) ^ _gmul(a[1], 13) ^ _gmul(a[2], 9) ^ _gmul(a[3], 14)


def _encrypt_block(key_schedule, block: bytes) -> bytes:
    s = list(block)
    _add_round_key(s, key_schedule, 0)
    for rnd in range(1, 14):
        s = [SBOX[b] for b in s]
        _shift_rows(s)
        _mix_columns(s)
        _add_round_key(s, key_schedule, rnd)
    s = [SBOX[b] for b in s]
    _shift_rows(s)
    _add_round_key(s, key_schedule, 14)
    return bytes(s)


def _decrypt_block(key_schedule, block: bytes) -> bytes:
    s = list(block)
    _add_round_key(s, key_schedule, 14)
    for rnd in range(13, 0, -1):
        _inv_shift_rows(s)
        s = [INV_SBOX[b] for b in s]
        _add_round_key(s, key_schedule, rnd)
        _inv_mix_columns(s)
    _inv_shift_rows(s)
    s = [INV_SBOX[b] for b in s]
    _add_round_key(s, key_schedule, 0)
    return bytes(s)


def aes256_cbc_encrypt(key: bytes, iv: bytes, data: bytes) -> bytes:
    if len(data) % 16:
        raise ValueError("CBC 要求数据长度为 16 的整数倍")
    schedule = _expand_key(key)
    out = bytearray()
    prev = iv
    for i in range(0, len(data), 16):
        block = bytes(x ^ y for x, y in zip(data[i:i + 16], prev))
        prev = _encrypt_block(schedule, block)
        out += prev
    return bytes(out)


def aes256_cbc_decrypt(key: bytes, iv: bytes, data: bytes) -> bytes:
    if len(data) % 16:
        raise ValueError("CBC 要求密文长度为 16 的整数倍")
    schedule = _expand_key(key)
    out = bytearray()
    prev = iv
    for i in range(0, len(data), 16):
        block = data[i:i + 16]
        plain = _decrypt_block(schedule, block)
        out += bytes(x ^ y for x, y in zip(plain, prev))
        prev = block
    return bytes(out)


# --------------------------------------------------------------------------
# 钉钉回调加解密
# --------------------------------------------------------------------------

class DingTalkCrypto:
    """钉钉回调信封的加解密与验签"""

    BLOCK_SIZE = 32  # 钉钉用的是 32 字节分块，特别注意

    def __init__(self, token: str, encoding_aes_key: str, owner_key: str):
        """
        token:            回调配置里的 Token
        encoding_aes_key: 回调配置里的 EncodingAESKey（43 位）
        owner_key:        企业 corpId（企业内部应用）或应用 AppKey，需与钉钉侧一致
        """
        self.token = token
        self.owner_key = owner_key
        padded = encoding_aes_key + "=" * (-len(encoding_aes_key) % 4)
        self.aes_key = base64.b64decode(padded)
        if len(self.aes_key) != 32:
            raise ValueError(f"EncodingAESKey 解码后应为 32 字节，实际 {len(self.aes_key)} 字节，请检查是否填错")
        self.iv = self.aes_key[:16]

    # ---- 签名 ----
    def signature(self, timestamp: str, nonce: str, encrypt: str) -> str:
        items = sorted([self.token, timestamp, nonce, encrypt])
        return hashlib.sha1("".join(items).encode("utf-8")).hexdigest()

    def verify(self, signature: str, timestamp: str, nonce: str, encrypt: str) -> bool:
        if not signature:
            return False
        return hmac.compare_digest(self.signature(timestamp, nonce, encrypt), signature.lower())

    # ---- 填充 ----
    def _pad(self, data: bytes) -> bytes:
        n = self.BLOCK_SIZE - len(data) % self.BLOCK_SIZE
        return data + bytes([n]) * n

    def _unpad(self, data: bytes) -> bytes:
        n = data[-1]
        if n < 1 or n > self.BLOCK_SIZE:
            raise ValueError("填充值非法，可能是密钥不匹配")
        return data[:-n]

    # ---- 加解密 ----
    def decrypt(self, encrypt_b64: str) -> str:
        raw = base64.b64decode(encrypt_b64)
        plain = self._unpad(aes256_cbc_decrypt(self.aes_key, self.iv, raw))
        body = plain[16:]
        msg_len = struct.unpack(">I", body[:4])[0]
        msg = body[4:4 + msg_len]
        owner = body[4 + msg_len:]
        if owner.decode("utf-8", "ignore") != self.owner_key:
            raise ValueError("owner_key 不匹配，corpId / AppKey 填错了")
        return msg.decode("utf-8")

    def encrypt(self, msg: str) -> str:
        text = msg.encode("utf-8")
        raw = os.urandom(16) + struct.pack(">I", len(text)) + text + self.owner_key.encode("utf-8")
        return base64.b64encode(aes256_cbc_encrypt(self.aes_key, self.iv, self._pad(raw))).decode("ascii")

    def reply_envelope(self, msg: str = "success", timestamp: str = "", nonce: str = "") -> dict:
        """拼出钉钉要求的加密应答体"""
        encrypt = self.encrypt(msg)
        return {
            "msg_signature": self.signature(timestamp, nonce, encrypt),
            "timeStamp": timestamp,
            "nonce": nonce,
            "encrypt": encrypt,
        }


# --------------------------------------------------------------------------
# 自检：AES 标准向量 + 钉钉加解密回环
# --------------------------------------------------------------------------

def _selftest() -> bool:
    ok = True

    # NIST SP 800-38A  F.2.5 / F.2.6  CBC-AES256
    key = bytes.fromhex("603deb1015ca71be2b73aef0857d77811f352c073b6108d72d9810a30914dff4")
    iv = bytes.fromhex("000102030405060708090a0b0c0d0e0f")
    plain = bytes.fromhex("6bc1bee22e409f96e93d7e117393172aae2d8a571e03ac9c9eb76fac45af8e51")
    expect = bytes.fromhex("f58c4c04d6e5f1ba779eabfb5f7bfbd69cfc4e967edb808d679f777bc6702c7d")

    got = aes256_cbc_encrypt(key, iv, plain)
    if got != expect:
        print("[FAIL] AES-256-CBC 加密向量不匹配")
        print("  期望:", expect.hex())
        print("  实际:", got.hex())
        ok = False
    else:
        print("[ OK ] AES-256-CBC 加密符合 NIST 标准向量")

    if aes256_cbc_decrypt(key, iv, got) != plain:
        print("[FAIL] AES-256-CBC 解密回环失败")
        ok = False
    else:
        print("[ OK ] AES-256-CBC 解密回环正常")

    # 钉钉信封回环
    aes_key_43 = base64.b64encode(bytes(range(32))).decode().rstrip("=")
    crypto = DingTalkCrypto("mytoken", aes_key_43, "ding_corp_or_appkey")
    sample = '{"msgtype":"text","text":{"content":"聚途平台告警：测试 中文 & 符号 \\"引号\\""}}'
    enc = crypto.encrypt(sample)
    dec = crypto.decrypt(enc)
    if dec != sample:
        print("[FAIL] 钉钉加解密回环失败")
        print("  原文:", sample)
        print("  解出:", dec)
        ok = False
    else:
        print("[ OK ] 钉钉信封加解密回环正常（含中文/引号）")

    sig = crypto.signature("1700000000000", "abc123", enc)
    if not crypto.verify(sig, "1700000000000", "abc123", enc):
        print("[FAIL] 签名校验失败")
        ok = False
    elif crypto.verify("0" * 40, "1700000000000", "abc123", enc):
        print("[FAIL] 错误签名被误判为有效")
        ok = False
    else:
        print("[ OK ] 签名生成与校验正常（错误签名被正确拒绝）")

    return ok


if __name__ == "__main__":
    raise SystemExit(0 if _selftest() else 1)
