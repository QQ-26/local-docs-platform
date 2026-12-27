"""Phần chuẩn bị chung cho mọi bài kiểm thử của auth-service.

Kiểm thử tự động là viết mã để máy tự dùng thử chương trình và so kết quả với điều mong đợi.
Pytest tự đọc tệp này trước khi chạy các bài.

Các hàm có dòng @pytest.fixture là đồ dùng chuẩn bị sẵn. Bài kiểm thử nào ghi tên fixture trong
ngoặc thì được đưa cho dùng.
"""

import os

# Đặt cấu hình giả trước khi nạp ứng dụng, vì ứng dụng đọc cấu hình ngay lúc nạp. Dùng cơ sở dữ liệu
# riêng ở cổng 5433 để không đụng dữ liệu thật.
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

# Mẫu để tìm mã trong đường dẫn của email.
TOKEN_RE = re.compile(r"token=([A-Za-z0-9_-]+)")


@pytest.fixture(scope="session", autouse=True)
def _create_schema():
    """Tạo ngăn và các bảng một lần cho cả lượt kiểm thử, xong thì xóa."""
    with engine.begin() as conn:
        conn.execute(text("CREATE SCHEMA IF NOT EXISTS auth"))
    Base.metadata.create_all(engine)
    yield
    Base.metadata.drop_all(engine)


@pytest.fixture(autouse=True)
def _clean_tables():
    """Dọn sạch dữ liệu sau mỗi bài để các bài không ảnh hưởng nhau."""
    yield
    with engine.begin() as conn:
        # CASCADE nghĩa là xóa luôn bảng tokens có liên kết tới users.
        conn.execute(text("TRUNCATE auth.users RESTART IDENTITY CASCADE"))


@pytest.fixture(autouse=True)
def outbox(monkeypatch):
    """Hộp thư giả. Thay vì gửi thư thật, mỗi bức thư được cất vào một danh sách để bài kiểm thử đọc
    lại.
    """
    sent: list[dict] = []

    def fake_send(to, subject, body):
        sent.append({"to": to, "subject": subject, "body": body})

    # monkeypatch là tạm thay một hàm bằng hàm khác, hết bài thì trả lại như cũ.
    monkeypatch.setattr(mailer, "send_email", fake_send)
    return sent


def token_in(mail: dict) -> str:
    """Lấy mã từ đường dẫn trong nội dung thư."""
    return TOKEN_RE.search(mail["body"]).group(1)


@pytest.fixture
# Trình duyệt giả để gọi API mà không cần mở máy chủ thật.
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture
def register_user(client, outbox):
    """Đăng ký một tài khoản và tự bấm đường dẫn xác nhận. Đặt verify=False để giữ trạng thái chưa xác
    nhận.
    """

    def _register(username="alice", email=None, password="Matkhau123", verify=True):
        email = email or f"{username}@demo.vn"
        r = client.post("/register", json={"username": username, "email": email, "password": password})
        if r.status_code == 201 and verify:
            mail = [m for m in outbox if m["to"] == email][-1]
            assert client.post("/verify-email", json={"token": token_in(mail)}).status_code == 200
        return r

    return _register


@pytest.fixture
# Đăng nhập rồi trả về vé.
def login_token(client):
    def _login(username="alice", password="Matkhau123"):
        return client.post("/login", json={"username": username, "password": password}).json()["access_token"]

    return _login
