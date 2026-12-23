"""附件上传与下载。

附件与数据库分离：库只存元数据，文件走存储层（本地磁盘 / MinIO）。
下载一律走后端校验，不直接暴露存储路径。
"""
import mimetypes
import os
from pathlib import Path

from django.conf import settings
from django.http import FileResponse, StreamingHttpResponse
from rest_framework.decorators import api_view, parser_classes
from rest_framework.parsers import FormParser, MultiPartParser

from apps.core.exceptions import BizError, ok
from apps.core.models import Attachment
from apps.core.storage import build_object_key, get_storage
from apps.core.services import audit

BIZ_TYPES = {
    "qc_doc": "质检资料",
    "qc_item": "质检产品行",
    "inq_sales": "询价销售附件",
    "inq_cost": "询价成本附件",
    "inq_quote": "询价报价附件",
    "user_import": "用户导入文件",
}


def _attachment_dict(att: Attachment) -> dict:
    return {
        "id": att.id,
        "file_name": att.file_name,
        "size": att.size,
        "mime": att.mime,
        "biz_type": att.biz_type,
        "biz_id": att.biz_id,
        "version": att.version,
        "uploaded_by": att.uploaded_by,
        "created_at": att.created_at.isoformat() if att.created_at else None,
        "download_url": f"/api/files/{att.id}",
    }


@api_view(["POST"])
@parser_classes([MultiPartParser, FormParser])
def upload(request):
    file_obj = request.FILES.get("file")
    if not file_obj:
        raise BizError("请选择要上传的文件")
    biz_type = str(request.data.get("biz_type", "")).strip()
    if biz_type not in BIZ_TYPES:
        raise BizError(f"未知的业务类型：{biz_type}")
    biz_id = request.data.get("biz_id")
    try:
        biz_id = int(biz_id) if biz_id not in (None, "", "0") else 0
    except (TypeError, ValueError):
        raise BizError("biz_id 不合法")

    ext = Path(file_obj.name).suffix.lower().lstrip(".")
    if ext not in settings.ATTACH_ALLOWED_EXT:
        raise BizError(f"不支持的文件类型：.{ext}")
    if file_obj.size > settings.ATTACH_MAX_MB * 1024 * 1024:
        raise BizError(f"文件超过 {settings.ATTACH_MAX_MB}MB 限制，请压缩或拆分后重试")

    object_key = build_object_key(biz_type, file_obj.name)
    storage = get_storage()
    size = storage.save(object_key, file_obj)

    att = Attachment.objects.create(
        biz_type=biz_type, biz_id=biz_id,
        file_name=file_obj.name, object_key=object_key, size=size,
        mime=file_obj.content_type or mimetypes.guess_type(file_obj.name)[0] or "",
        uploaded_by=request.user.id,
    )
    audit("file_upload", module="file", target_type="attachment", target_id=att.id,
          detail={"biz_type": biz_type, "biz_id": biz_id, "size": size})
    return ok(_attachment_dict(att), message="上传成功")

def _can_read_file(user, att: Attachment) -> bool:
    """按业务类型闸下载/列表权限。核心红线：成本附件绝不给没有 inq:cost:view 的人。"""
    if user.has_perm_code("admin:entry"):
        return True
    if att.biz_type == "inq_cost":
        return user.has_perm_code("inq:cost:view")
    if att.biz_type == "inq_quote":
        return user.has_perm_code("inq:quote:create") or user.has_perm_code("inq:all:view")
    if att.biz_type == "inq_sales":
        from apps.inquiry.models import Inquiry
        inq = Inquiry.objects.filter(pk=att.biz_id).first()
        return bool(inq and (inq.sales_id == user.id or user.has_perm_code("inq:process:view")))
    if att.biz_type in ("qc_doc", "qc_item"):
        if user.has_perm_code("qc:doc:view"):
            return True
        from apps.qc.models import QcDoc, QcDocItem
        if att.biz_type == "qc_doc":
            supplier_id = QcDoc.objects.filter(pk=att.biz_id).values_list("supplier_id", flat=True).first()
        else:
            supplier_id = (QcDocItem.objects.filter(pk=att.biz_id)
                           .values_list("doc__supplier_id", flat=True).first())
        return supplier_id is not None and supplier_id == user.supplier_id
    if att.biz_type == "user_import":
        return user.has_perm_code("admin:user:import")
    return False


@api_view(["GET"])
def download(request, pk: int):
    att = Attachment.objects.filter(pk=pk).first()
    if not att:
        raise BizError("附件不存在", code=404)
    if not _can_read_file(request.user, att):
        raise BizError("没有权限查看该附件", code=403)
    storage = get_storage()
    try:
        stream = storage.open_stream(att.object_key)
    except FileNotFoundError:
        raise BizError("附件文件已丢失，请联系管理员", code=404)

    if isinstance(stream, bytes):
        from io import BytesIO

        stream = BytesIO(stream)
    resp = FileResponse(stream, as_attachment=True, filename=att.file_name,
                        content_type=att.mime or "application/octet-stream")
    return resp


@api_view(["POST", "DELETE"])
def delete(request, pk: int):
    att = Attachment.objects.filter(pk=pk).first()
    if not att:
        raise BizError("附件不存在", code=404)
    if att.uploaded_by != request.user.id and not request.user.has_perm_code("admin:entry"):
        raise BizError("只能删除自己上传的附件", code=403)
    get_storage().delete(att.object_key)
    att.delete()
    audit("file_delete", module="file", target_type="attachment", target_id=pk)
    return ok(message="已删除")


@api_view(["GET"])
def list_by_biz(request):
    biz_type = request.query_params.get("biz_type", "")
    biz_id = request.query_params.get("biz_id")
    if not biz_type or not biz_id:
        raise BizError("缺少 biz_type 或 biz_id")
    rows = Attachment.objects.filter(biz_type=biz_type, biz_id=int(biz_id)).order_by("id")
    return ok([_attachment_dict(a) for a in rows if _can_read_file(request.user, a)])
