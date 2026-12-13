"""Cấu hình test của file-service. Test KHÔNG cần MinIO thật — storage được thay bằng bản giả."""

import os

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
def _create_schema():
    with engine.begin() as conn:
        conn.execute(text("CREATE SCHEMA IF NOT EXISTS files"))
    Base.metadata.create_all(engine)
    yield
    Base.metadata.drop_all(engine)


@pytest.fixture(autouse=True)
def _clean_tables():
    yield
    with engine.begin() as conn:
        # v3.2: bảng shares/share_recipients có khóa ngoại tới documents → TRUNCATE cùng lúc
        # v3.3 — Ngày 11: documents có khóa ngoại tới folders → thêm files.folders vào cùng câu lệnh
        conn.execute(
            text("TRUNCATE files.share_recipients, files.shares, files.documents, files.folders RESTART IDENTITY")
        )


@pytest.fixture(autouse=True)
def fake_storage(monkeypatch):
    """Thay MinIO bằng một dict trong bộ nhớ (kỹ thuật monkeypatch)."""
    store: dict[str, bytes] = {}

    def fake_upload(fileobj, object_key, content_type):
        store[object_key] = fileobj.read()

    def fake_delete(object_key):
        store.pop(object_key, None)

    def fake_presign(object_key, original_name):
        return f"http://localhost:9000/documents/{object_key}?X-Amz-Signature=fake"

    monkeypatch.setattr(storage, "upload_stream", fake_upload)
    monkeypatch.setattr(storage, "delete_object", fake_delete)
    monkeypatch.setattr(storage, "presigned_download_url", fake_presign)
    monkeypatch.setattr(storage, "storage_is_ready", lambda: True)
    return store


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


def make_token(user_id: int, minutes: int = 5) -> str:
    """Tự ký token giống hệt auth-service (cùng khóa, cùng issuer)."""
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
def auth():
    def _auth(user_id: int = 1) -> dict:
        return {"Authorization": f"Bearer {make_token(user_id)}"}

    return _auth
