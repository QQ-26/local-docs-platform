"""Kiểm thử chia sẻ tài liệu bằng đường dẫn.

Trong các bài này người số 1 là chủ tài liệu, người số 2 là người nhận, người số 3 là người
ngoài.
"""

import hashlib

from sqlalchemy import text

from app.database import engine


# Ba hàm phụ: tải tệp lên, tạo đường dẫn, mở đường dẫn.
def _upload(client, headers, name="tai-lieu.pdf"):
    r = client.post("/upload", headers=headers, files={"file": (name, b"%PDF-1.4 noi dung", "application/pdf")})
    return r.json()["id"]


def _share(client, headers, doc_id, days=7):
    return client.post(f"/{doc_id}/share", headers=headers, json={"expires_days": days})


def _open(client, headers, token):
    return client.post("/shared/open", headers=headers, json={"token": token})


# Đi hết quy trình: chia sẻ, mở, thấy trong danh sách, tải xuống.
def test_owner_shares_and_recipient_downloads(client, auth):
    doc_id = _upload(client, auth(1))
    r = _share(client, auth(1), doc_id)
    assert r.status_code == 201
    token = r.json()["token"]

    opened = _open(client, auth(2), token)
    assert opened.status_code == 200
    assert opened.json()["owner_username"] == "user1"
    assert opened.json()["is_owner"] is False

    items = client.get("/shared/", headers=auth(2)).json()
    assert [i["original_name"] for i in items] == ["tai-lieu.pdf"]
    d = client.get(f"/shared/{items[0]['share_id']}/download", headers=auth(2))
    assert d.status_code == 200
    assert d.json()["download_url"].startswith("http://localhost:9000/")


# Danh sách của chủ có nhãn cho biết tệp nào đang chia sẻ.
def test_owner_list_shows_shared_flag(client, auth):
    doc_id = _upload(client, auth(1))
    _upload(client, auth(1), name="khong-chia-se.pdf")
    _share(client, auth(1), doc_id)
    flags = {d["original_name"]: d["is_shared"] for d in client.get("/", headers=auth(1)).json()["items"]}
    assert flags == {"tai-lieu.pdf": True, "khong-chia-se.pdf": False}


# Người khác không tạo được đường dẫn cho tài liệu không phải của mình.
def test_only_owner_can_share_or_stop(client, auth):
    doc_id = _upload(client, auth(1))
    assert _share(client, auth(2), doc_id).status_code == 404
    assert client.delete(f"/{doc_id}/share", headers=auth(2)).status_code == 404


# Chưa đăng nhập thì không mở được đường dẫn.
def test_open_requires_login(client, auth):
    token = _share(client, auth(1), _upload(client, auth(1))).json()["token"]
    assert client.post("/shared/open", json={"token": token}).status_code == 401


# Mã bịa thì nhận 404. Thời hạn ngoài khoảng 1 đến 30 ngày thì nhận 422.
def test_invalid_token_and_expiry_range(client, auth):
    doc_id = _upload(client, auth(1))
    assert _open(client, auth(2), "x" * 43).status_code == 404
    assert _share(client, auth(1), doc_id, days=0).status_code == 422
    assert _share(client, auth(1), doc_id, days=31).status_code == 422


# Ngừng chia sẻ thì mọi người mất quyền ngay lập tức.
def test_stop_sharing_cuts_access_immediately(client, auth):
    doc_id = _upload(client, auth(1))
    token = _share(client, auth(1), doc_id).json()["token"]
    share_id = _open(client, auth(2), token).json()["share_id"]

    assert client.delete(f"/{doc_id}/share", headers=auth(1)).status_code == 204
    assert _open(client, auth(3), token).status_code == 404
    assert client.get("/shared/", headers=auth(2)).json() == []
    assert client.get(f"/shared/{share_id}/download", headers=auth(2)).status_code == 404
    assert client.get("/", headers=auth(1)).json()["items"][0]["is_shared"] is False


# Đường dẫn quá hạn thì bị từ chối.
def test_expired_link_is_rejected(client, auth):
    token = _share(client, auth(1), _upload(client, auth(1))).json()["token"]
    _open(client, auth(2), token)
    with engine.begin() as conn:
        conn.execute(text("UPDATE files.shares SET expires_at = now() - interval '1 minute'"))
    assert _open(client, auth(3), token).status_code == 404
    assert client.get("/shared/", headers=auth(2)).json() == []


# Vào thùng rác thì người nhận mất quyền ngay và khôi phục cũng không tự chia sẻ lại. Xóa vĩnh viễn thì
# đường dẫn và danh sách người nhận mất theo.
def test_deleting_document_removes_shares(client, auth):
    doc_id = _upload(client, auth(1))
    token = _share(client, auth(1), doc_id).json()["token"]
    _open(client, auth(2), token)
    assert client.delete(f"/{doc_id}", headers=auth(1)).status_code == 204
    assert client.get("/shared/", headers=auth(2)).json() == []
    assert client.post(f"/trash/{doc_id}/restore", headers=auth(1)).json()["is_shared"] is False
    assert client.get("/shared/", headers=auth(2)).json() == []
    assert _open(client, auth(3), token).status_code == 404
    client.delete(f"/{doc_id}", headers=auth(1))
    assert client.delete(f"/trash/{doc_id}", headers=auth(1)).status_code == 204
    with engine.connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM files.shares")).scalar() == 0
        assert conn.execute(text("SELECT count(*) FROM files.share_recipients")).scalar() == 0


# Người số 3 đoán được mã số nhưng chưa từng mở đường dẫn thì vẫn không tải được.
def test_only_recipients_can_download(client, auth):
    token = _share(client, auth(1), _upload(client, auth(1))).json()["token"]
    share_id = _open(client, auth(2), token).json()["share_id"]
    assert client.get(f"/shared/{share_id}/download", headers=auth(3)).status_code == 404


# Chủ tự mở đường dẫn của mình thì không bị tính là người nhận.
def test_owner_opening_own_link_is_not_recipient(client, auth):
    token = _share(client, auth(1), _upload(client, auth(1))).json()["token"]
    r = _open(client, auth(1), token)
    assert r.status_code == 200 and r.json()["is_owner"] is True
    assert client.get("/shared/", headers=auth(1)).json() == []


# Mở hai lần vẫn chỉ có một dòng trong danh sách.
def test_open_twice_no_duplicate(client, auth):
    token = _share(client, auth(1), _upload(client, auth(1))).json()["token"]
    _open(client, auth(2), token)
    _open(client, auth(2), token)
    assert len(client.get("/shared/", headers=auth(2)).json()) == 1


# Người nhận tự gỡ thì người nhận khác không bị ảnh hưởng.
def test_recipient_removes_from_own_list(client, auth):
    token = _share(client, auth(1), _upload(client, auth(1))).json()["token"]
    share_id = _open(client, auth(2), token).json()["share_id"]
    _open(client, auth(3), token)
    assert client.delete(f"/shared/{share_id}", headers=auth(2)).status_code == 204
    assert client.get("/shared/", headers=auth(2)).json() == []
    assert len(client.get("/shared/", headers=auth(3)).json()) == 1
    assert client.delete(f"/shared/{share_id}", headers=auth(2)).status_code == 404


# Cơ sở dữ liệu chỉ giữ bản băm của mã.
def test_db_stores_only_hash(client, auth):
    token = _share(client, auth(1), _upload(client, auth(1))).json()["token"]
    with engine.connect() as conn:
        stored = conn.execute(text("SELECT token_hash FROM files.shares")).scalar()
    assert stored == hashlib.sha256(token.encode()).hexdigest()
    assert token not in stored
