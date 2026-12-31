"""Kiểm thử xác nhận email và quên mật khẩu.

Mỗi hàm bắt đầu bằng test_ là một tình huống, gồm cả những cách mà kẻ xấu có thể thử.
"""

import pytest
from sqlalchemy import text

from app import mailer
from app.database import engine
from tests.conftest import token_in

LOGIN = {"username": "alice", "password": "Matkhau123"}


# ---- Xác nhận email ----
# Đăng ký xong phải có đúng một thư gửi đi, trong thư có đường dẫn xác nhận.
def test_register_sends_verification_email(register_user, outbox):
    r = register_user(verify=False)
    assert r.status_code == 201 and r.json()["email_verified"] is False
    assert len(outbox) == 1 and outbox[0]["to"] == "alice@demo.vn"
    assert "/verify-email.html?token=" in outbox[0]["body"]


# Chưa xác nhận email thì đăng nhập nhận 403.
def test_login_before_verify_returns_403(client, register_user):
    register_user(verify=False)
    r = client.post("/login", json=LOGIN)
    assert r.status_code == 403
    assert "chưa được xác nhận" in r.json()["detail"]


def test_unverified_wrong_password_still_401(client, register_user):
    """Sai mật khẩu thì vẫn là 401, để người lạ không biết tài khoản đã xác nhận hay chưa."""
    register_user(verify=False)
    assert client.post("/login", json={"username": "alice", "password": "SaiMatKhau"}).status_code == 401


# Xác nhận xong thì đăng nhập được.
def test_verify_then_login(client, register_user, outbox):
    register_user(verify=False)
    assert client.post("/verify-email", json={"token": token_in(outbox[0])}).status_code == 200
    assert client.post("/login", json=LOGIN).status_code == 200


# Đường dẫn xác nhận chỉ dùng được một lần.
def test_verify_link_single_use(client, register_user, outbox):
    register_user(verify=False)
    token = token_in(outbox[0])
    assert client.post("/verify-email", json={"token": token}).status_code == 200
    assert client.post("/verify-email", json={"token": token}).status_code == 400


# Mã bịa ra thì nhận 400.
def test_verify_invalid_token(client):
    assert client.post("/verify-email", json={"token": "x" * 43}).status_code == 400


# Xin thư mới thì đường dẫn trong thư cũ hết tác dụng.
def test_resend_invalidates_old_link(client, register_user, outbox):
    register_user(verify=False)
    old = token_in(outbox[0])
    r = client.post("/resend-verification", json={"email": "alice@demo.vn"})
    assert r.status_code == 202 and len(outbox) == 2
    assert client.post("/verify-email", json={"token": old}).status_code == 400
    assert client.post("/verify-email", json={"token": token_in(outbox[1])}).status_code == 200


# Email có thật hay không thì câu trả lời vẫn giống hệt nhau, để không ai dò được.
def test_resend_unknown_email_same_answer(client, register_user, outbox):
    register_user(verify=False)
    known = client.post("/resend-verification", json={"email": "alice@demo.vn"})
    unknown = client.post("/resend-verification", json={"email": "khongco@demo.vn"})
    assert known.status_code == unknown.status_code == 202
    assert known.json() == unknown.json()
    assert all(m["to"] != "khongco@demo.vn" for m in outbox)


def test_register_when_mail_server_down(client, monkeypatch, outbox):
    """Máy chủ thư hỏng thì đăng ký vẫn thành công. Khi thư chạy lại, bấm gửi lại là xác nhận được."""

    def broken(to, subject, body):
        raise ConnectionRefusedError("mailpit down")

    monkeypatch.setattr(mailer, "send_email", broken)
    r = client.post("/register", json={"username": "alice", "email": "alice@demo.vn", "password": "Matkhau123"})
    assert r.status_code == 201

    monkeypatch.setattr(mailer, "send_email", lambda to, subject, body: outbox.append({"to": to, "body": body}))
    client.post("/resend-verification", json={"email": "alice@demo.vn"})
    assert client.post("/verify-email", json={"token": token_in(outbox[-1])}).status_code == 200


# Sau khi xác nhận, thông tin tài khoản cho thấy email đã xác nhận.
def test_me_shows_email_verified(client, register_user, login_token):
    register_user()
    r = client.get("/me", headers={"Authorization": f"Bearer {login_token()}"})
    assert r.json()["email_verified"] is True


# ---- Quên mật khẩu ----
# Đi hết quy trình: xin đường dẫn, đặt mật khẩu mới, đăng nhập lại.
def test_reset_password_flow(client, register_user, outbox):
    register_user()
    outbox.clear()
    r = client.post("/forgot-password", json={"email": "ALICE@demo.vn"})
    assert r.status_code == 202 and len(outbox) == 1
    token = token_in(outbox[0])

    # Chưa bấm đường dẫn thì mật khẩu cũ vẫn dùng được.
    assert client.post("/login", json=LOGIN).status_code == 200

    # Đổi xong: mật khẩu cũ hết tác dụng, mật khẩu mới dùng được, có thư báo, và đường dẫn không dùng
    # lại được.
    r = client.post("/reset-password", json={"token": token, "new_password": "MatKhauMoi456"})
    assert r.status_code == 200
    assert client.post("/login", json=LOGIN).status_code == 401
    assert client.post("/login", json={"username": "alice", "password": "MatKhauMoi456"}).status_code == 200
    assert "vừa được thay đổi" in outbox[-1]["subject"]
    assert client.post("/reset-password", json={"token": token, "new_password": "LanThuHai789"}).status_code == 400


# Email chưa xác nhận thì không gửi đường dẫn đặt lại.
def test_forgot_password_unverified_email_sends_nothing(client, register_user, outbox):
    register_user(verify=False)
    outbox.clear()
    r = client.post("/forgot-password", json={"email": "alice@demo.vn"})
    assert r.status_code == 202
    assert outbox == []


# Email lạ cũng nhận câu trả lời giống hệt.
def test_forgot_password_unknown_email_same_answer(client, register_user):
    register_user()
    known = client.post("/forgot-password", json={"email": "alice@demo.vn"})
    unknown = client.post("/forgot-password", json={"email": "khongco@demo.vn"})
    assert known.status_code == unknown.status_code == 202
    assert known.json() == unknown.json()


# Đường dẫn quá hạn thì bị từ chối. Bài này sửa thẳng thời hạn trong cơ sở dữ liệu để khỏi phải chờ.
def test_reset_expired_link(client, register_user, outbox):
    register_user()
    client.post("/forgot-password", json={"email": "alice@demo.vn"})
    with engine.begin() as conn:
        conn.execute(text("UPDATE auth.tokens SET expires_at = now() - interval '1 minute'"))
    r = client.post("/reset-password", json={"token": token_in(outbox[-1]), "new_password": "MatKhauMoi456"})
    assert r.status_code == 400


# Xin đường dẫn mới thì đường dẫn cũ bị hủy.
def test_new_reset_link_invalidates_old(client, register_user, outbox):
    register_user()
    client.post("/forgot-password", json={"email": "alice@demo.vn"})
    old = token_in(outbox[-1])
    client.post("/forgot-password", json={"email": "alice@demo.vn"})
    assert client.post("/reset-password", json={"token": old, "new_password": "MatKhauMoi456"}).status_code == 400


# Mật khẩu mới quá ngắn hoặc có dấu thì nhận 422.
@pytest.mark.parametrize("password", ["123", "Mậtkhẩu123"])
def test_reset_bad_password(client, register_user, outbox, password):
    register_user()
    client.post("/forgot-password", json={"email": "alice@demo.vn"})
    r = client.post("/reset-password", json={"token": token_in(outbox[-1]), "new_password": password})
    assert r.status_code == 422


def test_token_stored_as_hash(client, register_user, outbox):
    """Cơ sở dữ liệu chỉ chứa bản băm 64 ký tự, không chứa mã gốc."""
    register_user(verify=False)
    raw = token_in(outbox[0])
    with engine.connect() as conn:
        stored = conn.execute(text("SELECT token_hash FROM auth.tokens")).scalar_one()
    assert stored != raw and len(stored) == 64
