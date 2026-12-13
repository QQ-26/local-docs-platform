"""Tầng Object Storage (MinIO, cùng API với AWS S3).

⚠️ VÌ SAO CÓ HAI CLIENT?
MinIO/S3 dùng chữ ký AWS SigV4, trong đó TÊN MÁY (Host) là một phần của chữ ký.
  • Trong mạng Docker, MinIO tên là   minio:9000
  • Với trình duyệt, MinIO là         localhost:9000
Ký bằng minio:9000 → trình duyệt không phân giải được tên "minio".
Tự thay "minio" bằng "localhost" trong URL → Host đổi → SignatureDoesNotMatch.
→ Client NỘI BỘ để thao tác dữ liệu; client CÔNG KHAI chỉ để KÝ URL (ký là phép tính tại chỗ, không gửi request).
"""

import unicodedata
from urllib.parse import quote

import boto3
from botocore.client import Config
from botocore.exceptions import BotoCoreError, ClientError

from app.config import settings

_cfg = Config(signature_version="s3v4", connect_timeout=3, read_timeout=60, retries={"max_attempts": 2})


def _client(endpoint: str):
    return boto3.client(
        "s3",
        endpoint_url=endpoint,
        aws_access_key_id=settings.minio_root_user,
        aws_secret_access_key=settings.minio_root_password,
        region_name="us-east-1",  # MinIO chấp nhận bất kỳ region nào; boto3 bắt buộc phải có
        config=_cfg,
    )


_s3_internal = _client(settings.minio_internal_endpoint)  # http://minio:9000  — upload / xóa / kiểm tra
_s3_public = _client(settings.minio_public_endpoint)  # http://localhost:9000 — CHỈ để ký URL


def upload_stream(fileobj, object_key: str, content_type: str) -> None:
    _s3_internal.upload_fileobj(fileobj, settings.minio_bucket, object_key, ExtraArgs={"ContentType": content_type})


def delete_object(object_key: str) -> None:
    _s3_internal.delete_object(Bucket=settings.minio_bucket, Key=object_key)


def _content_disposition(filename: str) -> str:
    """Header để trình duyệt lưu file đúng tên gốc, kể cả tên tiếng Việt có dấu (chuẩn RFC 5987)."""
    ascii_name = unicodedata.normalize("NFKD", filename).encode("ascii", "ignore").decode()
    ascii_name = ascii_name.replace('"', "").replace("\\", "") or "download"
    return f"attachment; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(filename)}"


def presigned_download_url(object_key: str, original_name: str) -> str:
    """URL tải trực tiếp từ MinIO, có hạn dùng, ký bằng endpoint CÔNG KHAI."""
    return _s3_public.generate_presigned_url(
        "get_object",
        Params={
            "Bucket": settings.minio_bucket,
            "Key": object_key,
            "ResponseContentDisposition": _content_disposition(original_name),
        },
        ExpiresIn=settings.minio_url_expire_seconds,
    )


def storage_is_ready() -> bool:
    """Dùng cho /health/ready: bucket có truy cập được không?"""
    try:
        _s3_internal.head_bucket(Bucket=settings.minio_bucket)
        return True
    except (ClientError, BotoCoreError):
        return False
