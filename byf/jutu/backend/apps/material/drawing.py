"""图纸脱敏接口（由独立 Flask 小工具原生集成到聚途平台）。

权限：与材料价格完全一致，统一使用 material:price:view。
流程：批量上传客户图纸 → 自动去红章（标准/强力/关闭）→ 网页手动涂抹 → 打包下载。
安全：
- 所有接口需 JWT + 权限码，会话按 owner_id 隔离，防止越权读取他人图纸；
- 处理记录（上传原图、去章图、打包 zip）24 小时后自动清理，不长期留存；
- 全程只在本平台服务器流转，不调用任何外部服务。
"""
from __future__ import annotations

import base64
import io
import json
import os
import re
import shutil
import threading
import time
import uuid
import zipfile

import numpy as np
from django.conf import settings
from django.http import FileResponse, HttpResponse
from PIL import Image
from rest_framework.decorators import api_view, parser_classes
from rest_framework.parsers import MultiPartParser

from apps.core.exceptions import BizError, ok
from apps.core.permissions import require_perm
from apps.core.services import audit

try:
    import pypdfium2 as pdfium
    HAS_PDF = True
except ImportError:
    HAS_PDF = False

PERM = "material:price:view"
DATA_DIR = settings.BASE_DIR / ".drawing_data"
DATA_DIR.mkdir(exist_ok=True)

PAGE_MAX_SIDE = 2400
RETENTION_HOURS = 24
CLEAN_INTERVAL = 3600
MAX_UPLOAD_BYTES = 500 * 1024 * 1024

_last_cleanup = 0.0
_cleanup_lock = threading.Lock()
_active_sessions: dict[str, float] = {}


def touch_session(sid: str):
    _active_sessions[sid] = time.time()


def cleanup_old_files() -> int:
    """删除超过 RETENTION_HOURS 小时的处理记录，返回删除条目数。"""
    global _last_cleanup
    with _cleanup_lock:
        _last_cleanup = time.time()
    if not DATA_DIR.is_dir():
        return 0
    cutoff = time.time() - RETENTION_HOURS * 3600
    removed = 0
    for item in DATA_DIR.iterdir():
        try:
            mtimes = [item.stat().st_mtime]
            if item.is_dir():
                for f in item.iterdir():
                    try:
                        mtimes.append(f.stat().st_mtime)
                    except OSError:
                        pass
            last_used = max(max(mtimes), _active_sessions.get(item.name, 0))
            if last_used >= cutoff:
                continue
            if item.is_dir():
                shutil.rmtree(item, ignore_errors=True)
            else:
                item.unlink()
            _active_sessions.pop(item.name, None)
            removed += 1
        except OSError:
            continue
    return removed


def _maybe_cleanup():
    """按需触发清理（多进程部署下无需依赖后台线程）。"""
    if time.time() - _last_cleanup >= CLEAN_INTERVAL:
        cleanup_old_files()


def _cleaner_loop():
    while True:
        try:
            cleanup_old_files()
        except Exception:
            pass
        time.sleep(CLEAN_INTERVAL)


if os.getenv("DRAWING_CLEANER_THREAD", "1") == "1":
    threading.Thread(target=_cleaner_loop, daemon=True).start()


# ---------------------------------------------------------------- 去章算法（与原工具一致）
def _dilate(mask, radius):
    m = mask.copy()
    for d in range(1, radius + 1):
        for axis in (0, 1):
            m |= np.roll(mask, d, axis=axis)
            m |= np.roll(mask, -d, axis=axis)
    return m


def remove_red_stamp(img: Image.Image, level: int = 1) -> Image.Image:
    """按颜色识别印章并涂白。level: 1=标准 2=强力(含暗红/紫红)。"""
    arr = np.asarray(img.convert("RGB")).astype(np.int16)
    r, g, b = arr[..., 0], arr[..., 1], arr[..., 2]

    if level >= 2:
        strong = (r > 70) & (r - g > 12) & (r - b > 12)
        weak = (r >= 90) & (r - g >= 3) & (r - b >= 3)
    else:
        strong = (r > 90) & (r - g > 25) & (r - b > 25)
        weak = (r >= 110) & (r - g >= 4) & (r - b >= 4)

    mask = strong.copy()
    for _ in range(5):
        add = _dilate(mask, 5) & weak & ~mask
        if not add.any():
            break
        mask |= add

    m = _dilate(mask, 3)
    arr[m] = (255, 255, 255)
    return Image.fromarray(arr.astype(np.uint8))


def fit_page_size(img: Image.Image) -> Image.Image:
    w, h = img.size
    side = max(w, h)
    if side > PAGE_MAX_SIDE:
        ratio = PAGE_MAX_SIDE / side
        img = img.resize((int(w * ratio), int(h * ratio)), Image.LANCZOS)
    return img


def load_page_image(filename: str, data: bytes) -> list:
    lower = filename.lower()
    pages = []
    if lower.endswith(".pdf"):
        if not HAS_PDF:
            raise RuntimeError("服务器未安装 PDF 支持库 pypdfium2")
        pdf = pdfium.PdfDocument(data)
        for page in pdf:
            w, h = page.get_size()
            scale = min(2.5, PAGE_MAX_SIDE / max(w, h))
            img = page.render(scale=scale).to_pil().convert("RGB")
            pages.append(fit_page_size(img))
    else:
        img = Image.open(io.BytesIO(data)).convert("RGB")
        pages.append(fit_page_size(img))
    return pages


# ---------------------------------------------------------------- 会话校验
def _session_dir(sid: str, user) -> str:
    if not re.fullmatch(r"[0-9a-f]{12}", sid):
        raise BizError("会话标识不正确", code=400)
    sdir = DATA_DIR / sid
    meta_path = sdir / "meta.json"
    if not sdir.is_dir() or not meta_path.is_file():
        raise BizError("处理记录不存在或已过期（24小时自动清理），请重新上传", code=404)
    try:
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
    except Exception:
        raise BizError("处理记录已损坏，请重新上传", code=404)
    if meta.get("owner_id") != user.id:
        raise BizError("无权访问他人的图纸处理记录", code=403)
    touch_session(sid)
    return str(sdir)


# ---------------------------------------------------------------- 接口
@api_view(["POST"])
@parser_classes([MultiPartParser])
def upload(request):
    require_perm(request.user, PERM)
    _maybe_cleanup()
    files = request.FILES.getlist("files")
    try:
        level = int(request.POST.get("level", "1"))
    except ValueError:
        level = 1
    if not files:
        raise BizError("没有收到文件")
    total_size = sum(f.size for f in files)
    if total_size > MAX_UPLOAD_BYTES:
        raise BizError("单次上传总量不能超过 500MB")

    sid = uuid.uuid4().hex[:12]
    sdir = DATA_DIR / sid
    sdir.mkdir(exist_ok=True)
    (sdir / "meta.json").write_text(
        json.dumps({"owner_id": request.user.id, "created_at": time.time()}), encoding="utf-8")
    touch_session(sid)

    pages, errors = [], []
    for f in files:
        orig_name = f.name or "未命名"
        stem = re.sub(r'[\\/:*?"<>|]', "_", os.path.splitext(orig_name)[0])
        data = f.read()
        try:
            imgs = load_page_image(orig_name, data)
        except Exception as e:
            errors.append(f"{orig_name}: {e}")
            continue
        if level > 0:
            imgs = [remove_red_stamp(im, level) for im in imgs]
        for idx, img in enumerate(imgs):
            pid = f"{len(pages):04d}"
            img.save(sdir / f"page_{pid}.png")
            pages.append({
                "id": pid, "source": orig_name, "stem": stem,
                "page": idx + 1, "total": len(imgs),
                "isPdf": orig_name.lower().endswith(".pdf"),
            })

    audit("material.drawing.upload", module="material", target_type="drawing_session",
          target_id=sid, detail={"files": len(files), "pages": len(pages), "level": level},
          user=request.user)
    return ok({"sessionId": sid, "pages": pages, "errors": errors})


@api_view(["GET"])
def get_image(request, sid: str, pid: str):
    require_perm(request.user, PERM)
    sdir = _session_dir(sid, request.user)
    if not re.fullmatch(r"\d{4}", pid):
        raise BizError("页码参数不正确", code=400)
    path = os.path.join(sdir, f"page_{pid}.png")
    if not os.path.isfile(path):
        raise BizError("页面不存在，请重新上传", code=404)
    return FileResponse(open(path, "rb"), content_type="image/png")


@api_view(["POST"])
def finish(request):
    require_perm(request.user, PERM)
    b = request.data if isinstance(request.data, dict) else {}
    sid = str(b.get("sessionId") or "")
    pages = b.get("pages") or []
    sdir = _session_dir(sid, request.user)
    if not pages:
        raise BizError("没有可处理的页面")

    out_dir = os.path.join(sdir, "output")
    os.makedirs(out_dir, exist_ok=True)
    groups = {}
    for p in pages:
        if p.get("image"):
            try:
                raw = base64.b64decode(p["image"].split(",", 1)[1])
                img = Image.open(io.BytesIO(raw)).convert("RGB")
            except Exception:
                raise BizError("页面图片数据损坏，请重新编辑")
        else:
            orig = os.path.join(sdir, f"page_{p['id']}.png")
            if not os.path.isfile(orig):
                raise BizError(f"页面 {p.get('id')} 不存在，请重新上传")
            img = Image.open(orig).convert("RGB")
        key = (p.get("source", ""), bool(p.get("isPdf")))
        groups.setdefault(key, []).append((int(p.get("page", 1)), p.get("stem", "图纸"), img))

    outputs = []
    for (source, is_pdf), items in groups.items():
        items.sort(key=lambda x: x[0])
        stem = items[0][1]
        if is_pdf and len(items) > 1:
            imgs = [im for _, _, im in items]
            out_name = f"{stem}_已处理.pdf"
            imgs[0].save(os.path.join(out_dir, out_name), "PDF",
                         save_all=True, append_images=imgs[1:], resolution=150)
        else:
            out_name = f"{stem}_已处理.png"
            items[0][2].save(os.path.join(out_dir, out_name), "PNG")
        outputs.append(out_name)

    zip_path = os.path.join(sdir, "已处理图纸.zip")
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for name in outputs:
            zf.write(os.path.join(out_dir, name), name)

    audit("material.drawing.finish", module="material", target_type="drawing_session",
          target_id=sid, detail={"files": len(outputs)}, user=request.user)
    return ok({"download": f"/api/drawing/download/{sid}"}, message="打包完成")


@api_view(["GET"])
def download(request, sid: str):
    require_perm(request.user, PERM)
    sdir = _session_dir(sid, request.user)
    zip_path = os.path.join(sdir, "已处理图纸.zip")
    if not os.path.isfile(zip_path):
        raise BizError("打包文件不存在，请先完成处理", code=404)
    audit("material.drawing.download", module="material", target_type="drawing_session",
          target_id=sid, user=request.user)
    resp = FileResponse(open(zip_path, "rb"), as_attachment=True, filename="已处理图纸.zip")
    return resp


@api_view(["GET"])
def cleanup(request):
    require_perm(request.user, PERM)
    return ok({"removed": cleanup_old_files(), "retentionHours": RETENTION_HOURS})
