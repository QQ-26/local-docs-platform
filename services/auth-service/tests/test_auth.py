def test_register_success(register_user):
    r = register_user()
    assert r.status_code == 201
    data = r.json()
    assert data["username"] == "alice"
    assert "password" not in data and "password_hash" not in data  # không bao giờ trả mật khẩu


def test_register_duplicate_username(register_user):
    register_user()
    assert register_user(email="khac@demo.vn").status_code == 409


def test_register_short_password(register_user):
    assert register_user(password="123").status_code == 422


def test_register_invalid_email(register_user):
    assert register_user(email="khong-phai-email").status_code == 422


def test_login_success(client, register_user):
    register_user()
    r = client.post("/login", json={"username": "alice", "password": "Matkhau123"})
    assert r.status_code == 200
    body = r.json()
    assert body["token_type"] == "bearer"
    assert body["access_token"].count(".") == 2  # header.payload.signature


def test_login_wrong_password(client, register_user):
    register_user()
    r = client.post("/login", json={"username": "alice", "password": "SaiMatKhau"})
    assert r.status_code == 401


def test_me_without_token(client):
    assert client.get("/me").status_code == 401


def test_me_with_valid_token(client, register_user, login_token):
    register_user()
    r = client.get("/me", headers={"Authorization": f"Bearer {login_token()}"})
    assert r.status_code == 200
    assert r.json()["username"] == "alice"
