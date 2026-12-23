"""BYF·聚途平台 后端一键启动引导脚本。

由 run_dev.bat 调用（也可以手动 `python bootstrap.py`）：

    python bootstrap.py           自检 → 装依赖 → 迁移 → 启动开发服务器
    python bootstrap.py --check   只做自检，不启动服务
    python bootstrap.py --port 8011

为什么逻辑放在 Python 而不是留在 .bat 里：cmd 按字节偏移读取批处理文件，
文件里出现中文（UTF-8 多字节）后行会被读偏，出现"某行被截断当成命令执行"的怪错。
bat 只留 ASCII 负责找 python，其余全部交给 Python 处理，中文输出不会乱、也不会读错行。
"""

from __future__ import annotations

import os
import pathlib
import shutil
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent
VENV_DIR = ROOT / ".venv"
VENV_PY = VENV_DIR / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
REQ_FILE = ROOT / "requirements.txt"
ENV_FILE = ROOT / ".env"
ENV_EXAMPLE = ROOT / ".env.example"
MIRROR = "https://pypi.tuna.tsinghua.edu.cn/simple"
MIN_PY = (3, 10)

STEPS = 6


def head() -> None:
    print()
    print("=" * 60)
    print("  BYF·聚途平台  后端启动自检")
    print("=" * 60)
    print()


def step(n: int, title: str) -> None:
    print("[%d/%d] %s" % (n, STEPS, title), flush=True)


def ok(msg: str = "OK") -> None:
    print("      " + msg, flush=True)


def bad(msg: str) -> None:
    print("      [X] " + msg, flush=True)


def warn(msg: str) -> None:
    print("      [!] " + msg, flush=True)


def die(msg: str, code: int = 1) -> None:
    print()
    print("-" * 60)
    bad(msg)
    print("-" * 60)
    print()
    sys.exit(code)


# ---------------------------------------------------------------- 步骤 1：解释器
def check_interpreter() -> None:
    step(1, "检查 Python 解释器")
    if sys.version_info < MIN_PY:
        bad("Python 版本过低：%s，需要 3.10 及以上" % sys.version.split()[0])
        die("请升级 Python 后重试")
    ok("Python %s（%s）" % (sys.version.split()[0], sys.executable))


# ---------------------------------------------------------------- 步骤 2：虚拟环境
def ensure_venv() -> None:
    step(2, "检查虚拟环境 .venv")
    if VENV_PY.exists() and _venv_runs():
        ok()
        return

    if VENV_PY.exists():
        warn(".venv 中的解释器无法运行，正在重建 ...")
    else:
        ok("未找到，正在创建（约 10 秒）...")
    shutil.rmtree(VENV_DIR, ignore_errors=True)
    rc = subprocess.call([sys.executable, "-m", "venv", str(VENV_DIR)])
    if rc != 0 or not VENV_PY.exists():
        die("创建虚拟环境失败。常见原因是磁盘权限、杀毒软件拦截，或缺少 venv 模块")
    ok("虚拟环境已就绪")


def _venv_runs() -> bool:
    try:
        return subprocess.call([str(VENV_PY), "-c", "import sys"],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) == 0
    except OSError:
        return False


# ---------------------------------------------------------------- 步骤 3：配置文件
def ensure_env_file() -> None:
    step(3, "检查 .env 配置文件")
    if ENV_FILE.exists():
        ok()
        return
    if ENV_EXAMPLE.exists():
        shutil.copyfile(ENV_EXAMPLE, ENV_FILE)
        ok("未找到，已从 .env.example 复制（本地默认 SQLite，无需改动）")
    else:
        warn("没有 .env 也没有 .env.example，将使用代码内默认值")


# ---------------------------------------------------------------- 步骤 4：依赖
def ensure_deps() -> None:
    step(4, "检查 Python 依赖包")
    sys.path.insert(0, str(ROOT))
    import check_deps  # noqa: PLC0415 - 必须在 venv 解释器里导入才能读对 sys.prefix

    code, details = check_deps.diagnose()

    if code == 12:
        bad(details[0])
        die("requirements.txt 缺失，无法安装依赖")

    if code == 11:
        warn("pip 不可用，尝试修复 ...")
        subprocess.call([sys.executable, "-m", "ensurepip", "--upgrade"],
                        stdout=subprocess.DEVNULL)
        code, details = check_deps.diagnose()
        if code == 11:
            die("虚拟环境已损坏且无法自动修复，请删除 .venv 目录后重新运行 run_dev.bat")

    if code == 0:
        ok(details[0])
        return

    for line in details:
        print("      " + line, flush=True)
    ok("开始安装依赖（首次约 1-3 分钟，请耐心等待）...")
    if not pip_install():
        die("依赖安装失败。请检查网络或代理，也可手动执行：\n"
            "          %s -m pip install -r requirements.txt" % VENV_PY)

    check_deps.write_stamp()
    code, details = check_deps.diagnose()
    if code != 0:
        for line in details:
            print("      " + line, flush=True)
        die("安装完成但自检仍未通过，请把上面的报错发给管理员")
    ok("依赖安装完成：" + details[0])


def pip_install() -> bool:
    base = [str(VENV_PY), "-m", "pip", "install", "--disable-pip-version-check",
            "-q", "-r", str(REQ_FILE)]
    if subprocess.call(base) == 0:
        return True
    warn("默认源失败，改用清华镜像重试 ...")
    return subprocess.call(base + ["-i", MIRROR]) == 0


# ---------------------------------------------------------------- 步骤 5：数据库
def migrate() -> None:
    step(5, "同步数据库结构与初始数据")
    rc = subprocess.call([str(VENV_PY), "manage.py", "migrate", "--noinput"], cwd=str(ROOT))
    if rc != 0:
        die("数据库迁移失败。请检查 .env 里的数据库配置；本地开发可删除 db.sqlite3 后重试")

    # 初始化只在空库时做一次。seed_init 是幂等的，但会把已停用的账号重新置为启用，
    # 每次启动都跑一遍会把管理员特意停用的人悄悄放回来。
    if _is_empty_db():
        print("      空库，正在初始化权限、角色与演示账号 ...", flush=True)
        rc = subprocess.call([str(VENV_PY), "manage.py", "seed_init"], cwd=str(ROOT))
        if rc != 0:
            die("初始化数据失败，请把上面的报错发给管理员")
        ok("初始化完成（含演示账号，见下方账号表）")
    else:
        ok("结构已是最新，数据已初始化过，跳过初始化")


def _is_empty_db() -> bool:
    try:
        out = subprocess.check_output(
            [str(VENV_PY), "manage.py", "shell", "-c",
             "from apps.core.models import SysUser; print(SysUser.objects.count())"],
            cwd=str(ROOT), stderr=subprocess.DEVNULL, text=True)
    except subprocess.CalledProcessError:
        return True
    lines = [x.strip() for x in out.strip().splitlines() if x.strip().isdigit()]
    return not lines or lines[-1] == "0"


# ---------------------------------------------------------------- 步骤 6：启动
def serve(port: str) -> None:
    step(6, "启动开发服务器")
    print()
    print("-" * 60)
    print("  接口健康检查：http://127.0.0.1:%s/api/health" % port)
    print("  管理入口登录：http://127.0.0.1:%s/api/auth/admin-login" % port)
    print("  局域网访问：  http://本机IP:%s（已监听 0.0.0.0）" % port)
    print()
    print("  初始账号：13800000000 / Admin@123     管理员（首次登录强制改密）")
    print("            13900000002 / Passw0rd123   质检员")
    print("            13900000001 / Supplier@123  供应商")
    print()
    print("  停止服务：Ctrl + C")
    print("-" * 60)
    print(flush=True)
    rc = subprocess.call([str(VENV_PY), "manage.py", "runserver", "0.0.0.0:%s" % port],
                         cwd=str(ROOT))
    sys.exit(rc)


# ---------------------------------------------------------------- 入口
def main() -> None:
    args = sys.argv[1:]
    if "--inner" in args:                      # 已经跑在 .venv 解释器里
        inner([a for a in args if a != "--inner"])
        return

    head()
    check_interpreter()
    ensure_venv()
    # 关键：依赖检查和 pip 安装必须在 .venv 解释器里执行，
    # 否则查的是系统 Python 的 site-packages，会一直误判缺包。
    rc = subprocess.call([str(VENV_PY), str(pathlib.Path(__file__).resolve()), "--inner"] + args,
                         cwd=str(ROOT))
    sys.exit(rc)


def inner(args: list[str]) -> None:
    only_check = "--check" in args
    port = "8000"
    if "--port" in args:
        idx = args.index("--port")
        if idx + 1 < len(args):
            port = args[idx + 1]
    port = os.environ.get("PORT", port)

    ensure_env_file()
    ensure_deps()
    migrate()

    if only_check:
        print("[6/%d] 仅自检模式，跳过启动" % STEPS)
        print()
        print("=" * 60)
        print("  自检通过，可以正常运行 run_dev.bat")
        print("=" * 60)
        print()
        return

    serve(port)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n已停止。")
