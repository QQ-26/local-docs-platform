"""Nói chuyện với kho tệp MinIO.

MinIO dùng chung cách giao tiếp với dịch vụ S3 của Amazon, nên ở đây dùng boto3, thư viện chính
thức của Amazon. Sau này chuyển lên S3 thật chỉ cần đổi địa chỉ, vùng và tài khoản.

Vì sao có hai đầu kết nối: đường dẫn tải tệp có chữ ký, và chữ ký tính cả tên máy. Trong mạng
Docker kho tên là minio:9000, còn trình duyệt chỉ biết localhost:9000. Ký bằng tên nào thì phải
truy cập bằng đúng tên đó, sửa tên sau khi ký là chữ ký sai.

Vì vậy đầu kết nối nội bộ dùng để tải lên và xóa, đầu kết nối công khai chỉ dùng để ký đường
dẫn. Ký là phép tính ngay tại chỗ, không cần kết nối tới kho.
"""

import unicodedata
from urllib.parse import quote

import boto3
from botocore.client import Config
from botocore.exceptions import BotoCoreError, ClientError

from app.config import settings

# Kiểu chữ ký s3v4, chờ kết nối tối đa 3 giây, hỏng thì thử lại.
_cfg = Config(signature_version="s3v4", connect_timeout=3, read_timeout=60, retries={"max_attempts": 2})


# Tạo một đầu kết nối tới kho theo địa chỉ cho trước. region_name là vùng đặt kho, MinIO không quan
# tâm giá trị nhưng S3 thật thì cần đúng.
def _client(endpoint: str):
    return boto3.client(
        "s3",
        endpoint_url=endpoint,
        aws_access_key_id=settings.minio_root_user,
        aws_secret_access_key=settings.minio_root_password,
        region_name=settings.minio_region,
        config=_cfg,
    )


# Đầu nội bộ dùng để làm việc với tệp, đầu công khai chỉ để ký đường dẫn.
_s3_internal = _client(settings.minio_internal_endpoint)
_s3_public = _client(settings.minio_public_endpoint)


# Đưa tệp lên kho. Đọc tới đâu gửi tới đó nên không tốn bộ nhớ.
def upload_stream(fileobj, object_key: str, content_type: str) -> None:
    _s3_internal.upload_fileobj(fileobj, settings.minio_bucket, object_key, ExtraArgs={"ContentType": content_type})


# Xóa tệp khỏi kho.
def delete_object(object_key: str) -> None:
    _s3_internal.delete_object(Bucket=settings.minio_bucket, Key=object_key)


def _content_disposition(filename: str) -> str:
    """Lời dặn để trình duyệt lưu tệp với đúng tên gốc, kể cả tên tiếng Việt có dấu."""
    # Chuẩn bị thêm một tên không dấu cho các trình duyệt cũ.
    ascii_name = unicodedata.normalize("NFKD", filename).encode("ascii", "ignore").decode()
    ascii_name = ascii_name.replace('"', "").replace("\\", "") or "download"
    return f"attachment; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(filename)}"


def presigned_download_url(object_key: str, original_name: str) -> str:
    """Tạo đường dẫn tải thẳng từ kho, có chữ ký và có hạn dùng. Trình duyệt dùng đường dẫn này mà
    không cần tài khoản kho.
    """
    return _s3_public.generate_presigned_url(
        "get_object",
        Params={
            "Bucket": settings.minio_bucket,
            "Key": object_key,
            "ResponseContentDisposition": _content_disposition(original_name),
        },
        ExpiresIn=settings.minio_url_expire_seconds,
    )


# Hỏi kho xem ngăn chứa documents có truy cập được không. Dùng cho địa chỉ /health/ready.
def storage_is_ready() -> bool:
    """Dùng cho /health/ready: bucket có truy cập được không?"""
    try:
        _s3_internal.head_bucket(Bucket=settings.minio_bucket)
        return True
    except (ClientError, BotoCoreError):
        return False
