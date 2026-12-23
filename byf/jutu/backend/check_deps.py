"""环境与依赖自检（可单独执行：python check_deps.py）。

检查三件事，按严重程度返回退出码：
    0   一切正常
    10  需要 pip install -r requirements.txt（缺包 / 版本不符 / requirements.txt 变动）
    11  虚拟环境损坏（pip 不可用、site-packages 缺失），需修复或重建 .venv
    12  requirements.txt 缺失

注意：只校验 requirements.txt 里声明过、且在 IMPORT_NAME 里有映射的包。
没做映射的包不校验，避免把 "pip 名 ≠ import 名" 的包误判成缺包。
"""

from __future__ import annotations

import hashlib
import importlib
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent
REQ_FILE = ROOT / "requirements.txt"
# 快照放在虚拟环境内部：删掉 .venv 时快照一起消失，不会出现"环境没了但快照还在"的错判
STAMP_FILE = pathlib.Path(sys.prefix) / "jutu-deps.stamp"

# pip 包名（小写、PEP503 规范化后）→ Python import 名
IMPORT_NAME = {
    "django": "django",
    "djangorestframework": "rest_framework",
    "django-cors-headers": "corsheaders",
    "psycopg": "psycopg",
    "psycopg-binary": "psycopg",       # 与 psycopg 同一个 import 包，二进制轮子
    "pyjwt": "jwt",
    "cryptography": "cryptography",
    "openpyxl": "openpyxl",
    "python-dotenv": "dotenv",
    "requests": "requests",
}

# 底层/编译期依赖，缺了上层包会自己报错，不必单独提示
SKIP = {"asgiref", "sqlparse", "tzdata", "cffi", "pycparser"}


def normalize(name: str) -> str:
    """PEP 503 规范化：Django_Cors_Headers == django-cors-headers。"""
    return name.strip().lower().replace("_", "-").split("[")[0]


def parse_requirements() -> list[tuple[str, str]]:
    if not REQ_FILE.exists():
        return []
    items: list[tuple[str, str]] = []
    for raw in REQ_FILE.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or line.startswith("-"):
            continue
        base = line
        for sep in ("==", ">=", "~=", "<=", "!=", ">"):
            base = base.split(sep)[0]
        version = line.split("==")[1].strip() if "==" in line else ""
        items.append((normalize(base), version))
    return items


def req_digest() -> str:
    return hashlib.md5(REQ_FILE.read_bytes()).hexdigest()


def venv_broken() -> bool:
    """虚拟环境本身是否损坏（python.exe 能跑，但 pip / site-packages 不可用）。"""
    import sysconfig

    purelib = sysconfig.get_paths().get("purelib") or ""
    if not purelib or not pathlib.Path(purelib).is_dir():
        return True
    try:
        importlib.import_module("pip")
    except Exception:  # noqa: BLE001
        return True
    return False


def diagnose() -> tuple[int, list[str]]:
    """返回 (退出码, 明细行)。明细行不带缩进，由调用方决定排版。"""
    if not REQ_FILE.exists():
        return 12, ["找不到 requirements.txt：%s" % REQ_FILE]
    if venv_broken():
        return 11, ["虚拟环境已损坏（pip 或 site-packages 不可用）"]

    missing: list[str] = []
    wrong_ver: list[str] = []
    for name, want in parse_requirements():
        if name in SKIP:
            continue
        module = IMPORT_NAME.get(name)
        if not module:
            continue  # 未映射的包不校验，避免误判
        try:
            mod = importlib.import_module(module)
        except Exception as exc:  # noqa: BLE001 - 这里就是要吞掉所有异常
            missing.append("%s（import %s 失败：%s）" % (name, module, exc.__class__.__name__))
            continue
        got = getattr(mod, "__version__", None)
        if want and got and got != want:
            wrong_ver.append("%s 需要 %s，实际 %s" % (name, want, got))

    details = []
    if missing:
        details.append("缺少依赖 %d 个：" % len(missing))
        details += ["  - " + m for m in missing]
    if wrong_ver:
        details.append("版本不一致 %d 个：" % len(wrong_ver))
        details += ["  - " + m for m in wrong_ver]
    if missing or wrong_ver:
        return 10, details

    stamped = STAMP_FILE.read_text(encoding="utf-8").strip() if STAMP_FILE.exists() else ""
    if stamped != req_digest():
        details.append("requirements.txt 有变动，需要同步依赖" if stamped else "首次运行，需要安装依赖")
        return 10, details

    checked = len([i for i in parse_requirements() if i[0] not in SKIP and i[0] in IMPORT_NAME])
    return 0, ["%d 个关键包齐全，版本与 requirements.txt 一致" % checked]


def write_stamp() -> None:
    """安装成功后记录快照。"""
    STAMP_FILE.write_text(req_digest(), encoding="utf-8")


def main() -> int:
    code, details = diagnose()
    prefix = {0: "[OK] ", 10: "[!] ", 11: "[X] ", 12: "[X] "}.get(code, "")
    for i, line in enumerate(details):
        print((prefix if i == 0 else "     ") + line)
    return code


if __name__ == "__main__":
    if "--stamp" in sys.argv:
        write_stamp()
        print("[OK] 已记录依赖快照，下次启动不会再重复安装")
        sys.exit(0)
    sys.exit(main())
