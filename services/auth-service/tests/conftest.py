"""Cấu hình chung cho test.

⚠️ Biến môi trường phải được đặt TRƯỚC khi import app, vì app/config.py đọc biến ngay lúc import.
"""

import os

os.environ["DATABASE_URL"] = os.getenv("TEST_DATABASE_URL", "postgresql://postgres:testpw@localhost:5433/testdb")
os.environ.setdefault("JWT_SECRET", "test-secret-khong-dung-o-moi-truong-that-0123456789")
os.environ["ENABLE_DEBUG_ENDPOINTS"] = "false"
os.environ["ROOT_PATH"] = ""

import re  # noqa: E402

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app import mailer  # noqa: E402
from app.database import Base, engine  # noqa: E402
from app.main import app  # noqa: E402

TOKEN_RE = re.compile(r"token=([A-Za-z0-9_-]+)")


@pytest.fixture(scope="session", autouse=True)
def _create_schema():
    """Tạo schema + bảng một lần cho cả phiên test, xóa khi xong."""
    with engine.begin() as conn:
        conn.execute(text("CREATE SCHEMA IF NOT EXISTS auth"))
    Base.metadata.create_all(engine)
    yield
    Base.metadata.drop_all(engine)


@pytest.fixture(autouse=True)
def _clean_tables():
    """Dọn dữ liệu sau MỖI test → các test độc lập, không phụ thuộc thứ tự chạy."""
    yield
    with engine.begin() as conn:
        # CASCADE: xóa luôn auth.tokens (có khóa ngoại tới users)
        conn.execute(text("TRUNCATE auth.users RESTART IDENTITY CASCADE"))


@pytest.fixture(autouse=True)
def outbox(monkeypatch):
    """Tuần 3 – Ngày 8: thay việc gửi SMTP thật bằng một danh sách trong bộ nhớ ("hộp thư giả")."""
    sent: list[dict] = []

    def fake_send(to, subject, body):
        sent.append({"to": to, "subject": subject, "body": body})

    monkeypatch.setattr(mailer, "send_email", fake_send)
    return sent


def token_in(mail: dict) -> str:
    """Lấy token từ link trong nội dung email."""
    return TOKEN_RE.search(mail["body"]).group(1)


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture
def register_user(client, outbox):
    """Đăng ký; mặc định tự "bấm" link xác nhận trong email (verify=False để giữ trạng thái chưa xác nhận)."""

    def _register(username="alice", email=None, password="Matkhau123", verify=True):
        email = email or f"{username}@demo.vn"
        r = client.post("/register", json={"username": username, "email": email, "password": password})
        if r.status_code == 201 and verify:
            mail = [m for m in outbox if m["to"] == email][-1]
            assert client.post("/verify-email", json={"token": token_in(mail)}).status_code == 200
        return r

    return _register


@pytest.fixture
def login_token(client):
    def _login(username="alice", password="Matkhau123"):
        return client.post("/login", json={"username": username, "password": password}).json()["access_token"]

    return _login
