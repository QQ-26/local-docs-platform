"""Phần chuẩn bị chung cho mọi bài kiểm thử của file-service.

Bài kiểm thử dùng PostgreSQL thật nhưng thay kho MinIO bằng một kho giả trong bộ nhớ, nên chạy
nhanh và không cần bật MinIO.
"""

import os

# Đặt cấu hình giả trước khi nạp ứng dụng, vì ứng dụng đọc cấu hình ngay lúc nạp.
os.environ["DATABASE_URL"] = os.getenv("TEST_DATABASE_URL", "postgresql://postgres:testpw@localhost:5433/testdb")
os.environ.setdefault("JWT_SECRET", "test-secret-khong-dung-o-moi-truong-that-0123456789")
os.environ.setdefault("MINIO_ROOT_USER", "test")
os.environ.setdefault("MINIO_ROOT_PASSWORD", "test-password")
os.environ["ENABLE_DEBUG_ENDPOINTS"] = "false"
os.environ["ROOT_PATH"] = ""

from datetime import datetime, timedelta, timezone  # noqa: E402

import jwt  # noqa: E402
import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app import storage  # noqa: E402
from app.config import settings  # noqa: E402
from app.database import Base, engine  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
# Tạo ngăn và các bảng một lần cho cả lượt kiểm thử, xong thì xóa.
def _create_schema():
    with engine.begin() as conn:
        conn.execute(text("CREATE SCHEMA IF NOT EXISTS files"))
    Base.metadata.create_all(engine)
    yield
    Base.metadata.drop_all(engine)


@pytest.fixture(autouse=True)
# Dọn sạch dữ liệu sau mỗi bài. Các bảng có liên kết với nhau nên phải dọn trong cùng một câu lệnh.
def _clean_tables():
    yield
    with engine.begin() as conn:
        conn.execute(
            text("TRUNCATE files.share_recipients, files.shares, files.documents, files.folders RESTART IDENTITY")
        )


@pytest.fixture(autouse=True)
def fake_storage(monkeypatch):
    """Kho giả: một danh sách trong bộ nhớ, tên tệp đi kèm nội dung."""
    store: dict[str, bytes] = {}

    def fake_upload(fileobj, object_key, content_type):
        store[object_key] = fileobj.read()

    def fake_delete(object_key):
        store.pop(object_key, None)

    def fake_presign(object_key, original_name):
        return f"http://localhost:9000/documents/{object_key}?X-Amz-Signature=fake"

    # Tạm thay bốn hàm làm việc với kho thật bằng bốn hàm giả.
    monkeypatch.setattr(storage, "upload_stream", fake_upload)
    monkeypatch.setattr(storage, "delete_object", fake_delete)
    monkeypatch.setattr(storage, "presigned_download_url", fake_presign)
    monkeypatch.setattr(storage, "storage_is_ready", lambda: True)
    return store


@pytest.fixture
# Trình duyệt giả để gọi API mà không cần mở máy chủ thật.
def client():
    with TestClient(app) as c:
        yield c


def make_token(user_id: int, minutes: int = 5) -> str:
    """Tự làm vé đăng nhập giống hệt auth-service, vì dùng chung chìa khóa và tên nơi phát."""
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user_id),
        "username": f"user{user_id}",
        "iat": now,
        "exp": now + timedelta(minutes=minutes),
        "iss": settings.jwt_issuer,
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


@pytest.fixture
# Trả về phần đầu yêu cầu có kèm vé của người dùng số user_id.
def auth():
    def _auth(user_id: int = 1) -> dict:
        return {"Authorization": f"Bearer {make_token(user_id)}"}

    return _auth
