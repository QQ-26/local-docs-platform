"""Tuần 3 – Ngày 8: xác nhận email (kiểu cứng) + quên mật khẩu bằng link đặt lại."""

from sqlalchemy import text

from app import mailer
from app.database import engine
from tests.conftest import token_in

LOGIN = {"username": "alice", "password": "Matkhau123"}


# ───────────── Xác nhận email ─────────────
def test_register_sends_verification_email(register_user, outbox):
    r = register_user(verify=False)
    assert r.status_code == 201 and r.json()["email_verified"] is False
    assert len(outbox) == 1 and outbox[0]["to"] == "alice@demo.vn"
    assert "/verify-email.html?token=" in outbox[0]["body"]


def test_login_before_verify_returns_403(client, register_user):
    register_user(verify=False)
    r = client.post("/login", json=LOGIN)
    assert r.status_code == 403
    assert "chưa được xác nhận" in r.json()["detail"]


def test_unverified_wrong_password_still_401(client, register_user):
    """Sai mật khẩu → 401 như thường: người lạ không biết được tài khoản đã xác nhận hay chưa."""
    register_user(verify=False)
    assert client.post("/login", json={"username": "alice", "password": "SaiMatKhau"}).status_code == 401


def test_verify_then_login(client, register_user, outbox):
    register_user(verify=False)
    assert client.post("/verify-email", json={"token": token_in(outbox[0])}).status_code == 200
    assert client.post("/login", json=LOGIN).status_code == 200


def test_verify_link_single_use(client, register_user, outbox):
    register_user(verify=False)
    token = token_in(outbox[0])
    assert client.post("/verify-email", json={"token": token}).status_code == 200
    assert client.post("/verify-email", json={"token": token}).status_code == 400


def test_verify_invalid_token(client):
    assert client.post("/verify-email", json={"token": "x" * 43}).status_code == 400


def test_resend_invalidates_old_link(client, register_user, outbox):
    register_user(verify=False)
    old = token_in(outbox[0])
    r = client.post("/resend-verification", json={"email": "alice@demo.vn"})
    assert r.status_code == 202 and len(outbox) == 2
    assert client.post("/verify-email", json={"token": old}).status_code == 400  # link cũ hết hiệu lực
    assert client.post("/verify-email", json={"token": token_in(outbox[1])}).status_code == 200


def test_resend_unknown_email_same_answer(client, register_user, outbox):
    register_user(verify=False)
    known = client.post("/resend-verification", json={"email": "alice@demo.vn"})
    unknown = client.post("/resend-verification", json={"email": "khongco@demo.vn"})
    assert known.status_code == unknown.status_code == 202
    assert known.json() == unknown.json()  # ⭐ không dò được email nào đã đăng ký
    assert all(m["to"] != "khongco@demo.vn" for m in outbox)


def test_register_when_mail_server_down(client, monkeypatch, outbox):
    """Mailpit tắt → đăng ký VẪN thành công; bật lại thì "Gửi lại email xác nhận" dùng được."""

    def broken(to, subject, body):
        raise ConnectionRefusedError("mailpit down")

    monkeypatch.setattr(mailer, "send_email", broken)
    r = client.post("/register", json={"username": "alice", "email": "alice@demo.vn", "password": "Matkhau123"})
    assert r.status_code == 201

    monkeypatch.setattr(mailer, "send_email", lambda to, subject, body: outbox.append({"to": to, "body": body}))
    client.post("/resend-verification", json={"email": "alice@demo.vn"})
    assert client.post("/verify-email", json={"token": token_in(outbox[-1])}).status_code == 200


def test_me_shows_email_verified(client, register_user, login_token):
    register_user()
    r = client.get("/me", headers={"Authorization": f"Bearer {login_token()}"})
    assert r.json()["email_verified"] is True


# ───────────── Quên mật khẩu ─────────────
def test_reset_password_flow(client, register_user, outbox):
    register_user()
    outbox.clear()
    r = client.post("/forgot-password", json={"email": "ALICE@demo.vn"})  # không phân biệt hoa/thường
    assert r.status_code == 202 and len(outbox) == 1
    token = token_in(outbox[0])

    # Chưa bấm link → mật khẩu cũ VẪN dùng được (người lạ bấm "Quên mật khẩu" không phá được tài khoản)
    assert client.post("/login", json=LOGIN).status_code == 200

    r = client.post("/reset-password", json={"token": token, "new_password": "MatKhauMoi456"})
    assert r.status_code == 200
    assert client.post("/login", json=LOGIN).status_code == 401  # mật khẩu cũ hết tác dụng
    assert client.post("/login", json={"username": "alice", "password": "MatKhauMoi456"}).status_code == 200
    assert "vừa được thay đổi" in outbox[-1]["subject"]  # có email báo đổi mật khẩu
    # Link chỉ dùng được 1 lần
    assert client.post("/reset-password", json={"token": token, "new_password": "LanThuHai789"}).status_code == 400


def test_forgot_password_unverified_email_sends_nothing(client, register_user, outbox):
    register_user(verify=False)
    outbox.clear()
    r = client.post("/forgot-password", json={"email": "alice@demo.vn"})
    assert r.status_code == 202
    assert outbox == []  # email chưa xác nhận → không gửi link đặt lại


def test_forgot_password_unknown_email_same_answer(client, register_user):
    register_user()
    known = client.post("/forgot-password", json={"email": "alice@demo.vn"})
    unknown = client.post("/forgot-password", json={"email": "khongco@demo.vn"})
    assert known.status_code == unknown.status_code == 202
    assert known.json() == unknown.json()


def test_reset_expired_link(client, register_user, outbox):
    register_user()
    client.post("/forgot-password", json={"email": "alice@demo.vn"})
    with engine.begin() as conn:
        conn.execute(text("UPDATE auth.tokens SET expires_at = now() - interval '1 minute'"))  # cho link hết hạn
    r = client.post("/reset-password", json={"token": token_in(outbox[-1]), "new_password": "MatKhauMoi456"})
    assert r.status_code == 400


def test_new_reset_link_invalidates_old(client, register_user, outbox):
    register_user()
    client.post("/forgot-password", json={"email": "alice@demo.vn"})
    old = token_in(outbox[-1])
    client.post("/forgot-password", json={"email": "alice@demo.vn"})
    assert client.post("/reset-password", json={"token": old, "new_password": "MatKhauMoi456"}).status_code == 400


def test_reset_short_password(client, register_user, outbox):
    register_user()
    client.post("/forgot-password", json={"email": "alice@demo.vn"})
    r = client.post("/reset-password", json={"token": token_in(outbox[-1]), "new_password": "123"})
    assert r.status_code == 422


def test_token_stored_as_hash(client, register_user, outbox):
    """CSDL chỉ chứa SHA-256 của token, không chứa token gốc trong link."""
    register_user(verify=False)
    raw = token_in(outbox[0])
    with engine.connect() as conn:
        stored = conn.execute(text("SELECT token_hash FROM auth.tokens")).scalar_one()
    assert stored != raw and len(stored) == 64
