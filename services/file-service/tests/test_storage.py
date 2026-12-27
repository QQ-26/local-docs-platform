# Kiểm thử bộ nhớ của từng người: đã dùng bao nhiêu, và chặn tải lên khi hết chỗ.

from app.config import settings

MB = 1024 * 1024


def _upload(client, headers, size):
    return client.post("/upload", headers=headers, files={"file": ("tep.pdf", b"x" * size, "application/pdf")})


def _used(client, headers):
    return client.get("/storage", headers=headers).json()["used_bytes"]


# Chưa có vé thì nhận 401. Người mới thì đã dùng 0, và mỗi người chỉ tính tệp của chính mình.
def test_storage_counts_own_files(client, auth):
    assert client.get("/storage").status_code == 401
    assert client.get("/storage", headers=auth(1)).json() == {
        "used_bytes": 0,
        "quota_bytes": settings.storage_quota_mb * MB,
    }
    _upload(client, auth(1), 100)
    _upload(client, auth(1), 50)
    _upload(client, auth(2), 7)
    assert _used(client, auth(1)) == 150
    assert _used(client, auth(2)) == 7


# Vào thùng rác thì vẫn chiếm chỗ, xóa vĩnh viễn mới lấy lại được chỗ.
def test_trash_still_uses_storage(client, auth):
    doc_id = _upload(client, auth(1), 100).json()["id"]
    client.delete(f"/{doc_id}", headers=auth(1))
    assert _used(client, auth(1)) == 100
    client.delete(f"/trash/{doc_id}", headers=auth(1))
    assert _used(client, auth(1)) == 0


# Tạm hạ mức xuống 1 MB. Dùng vừa đủ thì được, thêm 1 byte là bị chặn và kho không có thêm tệp nào.
# Người khác không bị ảnh hưởng.
def test_upload_over_quota(client, auth, monkeypatch, fake_storage):
    monkeypatch.setattr(settings, "storage_quota_mb", 1)
    first = _upload(client, auth(1), MB)
    assert first.status_code == 201
    r = _upload(client, auth(1), 1)
    assert r.status_code == 413
    assert "Bộ nhớ" in r.json()["detail"]
    assert len(fake_storage) == 1
    assert _used(client, auth(1)) == MB
    assert _upload(client, auth(2), 1).status_code == 201
    # Dọn chỗ xong thì tải lên lại được.
    client.delete(f"/{first.json()['id']}", headers=auth(1))
    client.delete("/trash/", headers=auth(1))
    assert _upload(client, auth(1), 1).status_code == 201
