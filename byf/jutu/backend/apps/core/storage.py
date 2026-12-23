"""文件存储抽象：本地磁盘 / MinIO，对外只暴露 save() / open_stream() / presigned_url()。

附件与数据库分离：库里只存 object_key，真实文件在存储层。
切换存储只改 STORAGE_BACKEND，业务代码不用动。
"""
import datetime as dt
import hashlib
import mimetypes
import os
import uuid
from pathlib import Path

from django.conf import settings


def build_object_key(prefix: str, filename: str) -> str:
    """按日期分层，避免单目录文件过多：qc/2026/11/16/uuid.pdf"""
    today = dt.date.today()
    ext = Path(filename).suffix.lower()
    return f"{prefix}/{today:%Y/%m/%d}/{uuid.uuid4().hex}{ext}"


class LocalStorage:
    def __init__(self):
        self.root = Path(settings.MEDIA_ROOT)
        self.root.mkdir(parents=True, exist_ok=True)

    def save(self, object_key: str, file_obj) -> int:
        target = self.root / object_key
        target.parent.mkdir(parents=True, exist_ok=True)
        size = 0
        with open(target, "wb") as fh:
            for chunk in file_obj.chunks():
                fh.write(chunk)
                size += len(chunk)
        return size

    def open_stream(self, object_key: str):
        path = self.root / object_key
        if not path.exists():
            raise FileNotFoundError(object_key)
        return open(path, "rb")

    def delete(self, object_key: str) -> bool:
        path = self.root / object_key
        if path.exists():
            path.unlink()
            return True
        return False

    def presigned_url(self, object_key: str, expires: int = 600) -> str:
        # 本地开发直接走静态下载接口，由后端校验权限后回文件
        return f"/api/files/{object_key}"


class MinioStorage:
    def __init__(self):
        from minio import Minio  # 延迟导入，未装依赖的本地环境也能跑

        self.client = Minio(
            settings.MINIO_ENDPOINT,
            access_key=settings.MINIO_ACCESS_KEY,
            secret_key=settings.MINIO_SECRET_KEY,
            secure=settings.MINIO_SECURE,
        )
        self.bucket = settings.MINIO_BUCKET
        if not self.client.bucket_exists(self.bucket):
            self.client.make_bucket(self.bucket)

    def save(self, object_key: str, file_obj) -> int:
        file_obj.seek(0, os.SEEK_END)
        size = file_obj.tell()
        file_obj.seek(0)
        self.client.put_object(
            self.bucket, object_key, file_obj, size,
            content_type=mimetypes.guess_type(object_key)[0] or "application/octet-stream",
        )
        return size

    def open_stream(self, object_key: str):
        return self.client.get_object(self.bucket, object_key)

    def delete(self, object_key: str) -> bool:
        self.client.remove_object(self.bucket, object_key)
        return True

    def presigned_url(self, object_key: str, expires: int = 600) -> str:
        return self.client.presigned_get_object(
            self.bucket, object_key, expires=dt.timedelta(seconds=expires)
        )


def get_storage():
    if settings.STORAGE_BACKEND == "minio":
        return MinioStorage()
    return LocalStorage()


def file_sha256(file_obj) -> str:
    h = hashlib.sha256()
    for chunk in file_obj.chunks():
        h.update(chunk)
    file_obj.seek(0)
    return h.hexdigest()
