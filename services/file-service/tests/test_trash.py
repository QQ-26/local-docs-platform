"""Kiểm thử thùng rác: xóa, khôi phục, xóa vĩnh viễn, dọn sạch."""

from app import storage


# Hàm phụ: tải lên một tệp rồi trả về mã số của nó.
def _upload(client, headers, name="tai-lieu.pdf", folder_id=None):
    data = {} if folder_id is None else {"folder_id": str(folder_id)}
    files = {"file": (name, b"%PDF-1.4 noi dung", "application/pdf")}
    return client.post("/upload", headers=headers, files=files, data=data).json()["id"]


def _trash_ids(client, headers):
    return [d["id"] for d in client.get("/trash/", headers=headers).json()]


# Bấm Xóa thì tài liệu rời danh sách và vào thùng rác, còn tệp trong kho vẫn nguyên.
def test_delete_moves_to_trash_and_keeps_file(client, auth, fake_storage):
    doc = _upload(client, auth(1))
    assert client.delete(f"/{doc}", headers=auth(1)).status_code == 204
    assert client.get("/", headers=auth(1)).json()["total"] == 0
    assert client.get("/stats", headers=auth(1)).json()["total"] == 0
    assert client.get(f"/{doc}/download", headers=auth(1)).status_code == 404
    items = client.get("/trash/", headers=auth(1)).json()
    assert [d["id"] for d in items] == [doc]
    assert items[0]["deleted_at"] is not None
    assert len(fake_storage) == 1


# Khôi phục thì tài liệu về đúng thư mục cũ và tải được như trước.
def test_restore_returns_to_old_folder(client, auth):
    folder = client.post("/folders/", headers=auth(1), json={"name": "Học kỳ 1"}).json()["id"]
    doc = _upload(client, auth(1), folder_id=folder)
    client.delete(f"/{doc}", headers=auth(1))
    r = client.post(f"/trash/{doc}/restore", headers=auth(1))
    assert r.status_code == 200
    assert r.json()["folder_id"] == folder
    assert _trash_ids(client, auth(1)) == []
    assert client.get(f"/{doc}/download", headers=auth(1)).status_code == 200


# Thư mục chỉ còn tài liệu trong thùng rác thì vẫn xóa được, lúc khôi phục tài liệu về thư mục gốc.
def test_restore_to_root_when_folder_is_gone(client, auth):
    folder = client.post("/folders/", headers=auth(1), json={"name": "Tạm"}).json()["id"]
    doc = _upload(client, auth(1), folder_id=folder)
    client.delete(f"/{doc}", headers=auth(1))
    assert client.delete(f"/folders/{folder}", headers=auth(1)).status_code == 204
    r = client.post(f"/trash/{doc}/restore", headers=auth(1))
    assert r.status_code == 200
    assert r.json()["folder_id"] is None


# Xóa vĩnh viễn thì mất ở cả kho lẫn cơ sở dữ liệu. Tài liệu chưa vào thùng rác thì không xóa thẳng được.
def test_delete_forever_removes_everywhere(client, auth, fake_storage):
    doc = _upload(client, auth(1))
    assert client.delete(f"/trash/{doc}", headers=auth(1)).status_code == 404
    client.delete(f"/{doc}", headers=auth(1))
    assert client.delete(f"/trash/{doc}", headers=auth(1)).status_code == 204
    assert fake_storage == {}
    assert _trash_ids(client, auth(1)) == []
    assert client.post(f"/trash/{doc}/restore", headers=auth(1)).status_code == 404


# Dọn sạch chỉ xóa thùng rác của mình, không đụng tài liệu đang dùng và thùng rác của người khác.
def test_empty_trash_only_touches_own_trash(client, auth, fake_storage):
    keep = _upload(client, auth(1), "giu-lai.pdf")
    for name in ("a.pdf", "b.pdf"):
        client.delete(f"/{_upload(client, auth(1), name)}", headers=auth(1))
    other = _upload(client, auth(2))
    client.delete(f"/{other}", headers=auth(2))
    assert client.delete("/trash/", headers=auth(1)).status_code == 204
    assert _trash_ids(client, auth(1)) == []
    assert _trash_ids(client, auth(2)) == [other]
    assert [d["id"] for d in client.get("/", headers=auth(1)).json()["items"]] == [keep]
    assert len(fake_storage) == 2


# Người khác không xem, không khôi phục, không xóa được tài liệu trong thùng rác của mình.
def test_trash_is_private(client, auth):
    doc = _upload(client, auth(1))
    client.delete(f"/{doc}", headers=auth(1))
    assert _trash_ids(client, auth(2)) == []
    assert client.get(f"/trash/{doc}/download", headers=auth(1)).status_code == 200
    assert client.get(f"/trash/{doc}/download", headers=auth(2)).status_code == 404
    assert client.post(f"/trash/{doc}/restore", headers=auth(2)).status_code == 404
    assert client.delete(f"/trash/{doc}", headers=auth(2)).status_code == 404
    assert client.get("/trash/").status_code == 401


# Kho tệp bị lỗi thì báo 502 và tài liệu vẫn nằm trong thùng rác, không bị mất.
def test_storage_error_keeps_document_in_trash(client, auth, monkeypatch):
    doc = _upload(client, auth(1))
    client.delete(f"/{doc}", headers=auth(1))

    def broken(object_key):
        raise RuntimeError("kho đang tắt")

    monkeypatch.setattr(storage, "delete_object", broken)
    assert client.delete(f"/trash/{doc}", headers=auth(1)).status_code == 502
    assert _trash_ids(client, auth(1)) == [doc]
