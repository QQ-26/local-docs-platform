"""Kiểm thử thư mục."""


# Ba hàm phụ: tạo thư mục, tải tệp lên, lấy danh sách tên tệp.
def _folder(client, headers, name, parent_id=None):
    return client.post("/folders/", headers=headers, json={"name": name, "parent_id": parent_id})


def _upload(client, headers, name="tai-lieu.pdf", folder_id=None):
    data = {} if folder_id is None else {"folder_id": str(folder_id)}
    return client.post("/upload", headers=headers, data=data, files={"file": (name, b"noi dung", "application/pdf")})


def _names(client, headers, **params):
    r = client.get("/", headers=headers, params=params)
    assert r.status_code == 200
    return sorted(d["original_name"] for d in r.json()["items"])


# Tạo được thư mục lồng nhau và chỉ thấy thư mục của mình.
def test_create_nested_and_list_only_own(client, auth):
    hk1 = _folder(client, auth(1), "Học kỳ 1")
    assert hk1.status_code == 201
    mon = _folder(client, auth(1), "Môn A", hk1.json()["id"])
    assert mon.status_code == 201
    assert mon.json()["parent_id"] == hk1.json()["id"]
    _folder(client, auth(2), "Của user 2")
    r = client.get("/folders/", headers=auth(1))
    assert sorted(f["name"] for f in r.json()) == ["Học kỳ 1", "Môn A"]


# Trùng tên trong cùng một chỗ thì nhận 409. Khác thư mục cha hoặc khác người thì được.
def test_duplicate_name_in_same_parent_409(client, auth):
    assert _folder(client, auth(1), "Báo cáo").status_code == 201
    assert _folder(client, auth(1), "Báo cáo").status_code == 409
    parent = _folder(client, auth(1), "Học kỳ 1").json()["id"]
    assert _folder(client, auth(1), "Báo cáo", parent).status_code == 201
    assert _folder(client, auth(2), "Báo cáo").status_code == 201


# Tên trống, tên có dấu gạch chéo hoặc tên quá dài thì nhận 422.
def test_invalid_name_422(client, auth):
    assert _folder(client, auth(1), "   ").status_code == 422
    assert _folder(client, auth(1), "a/b").status_code == 422
    assert _folder(client, auth(1), "x" * 101).status_code == 422


# Tạo được 5 cấp, cấp thứ 6 bị từ chối.
def test_max_depth(client, auth):
    parent = None
    for level in range(1, 6):
        r = _folder(client, auth(1), f"Cap {level}", parent)
        assert r.status_code == 201
        parent = r.json()["id"]
    assert _folder(client, auth(1), "Cap 6", parent).status_code == 400


# Tải thẳng vào thư mục được, và tìm kiếm thì tìm trong mọi thư mục.
def test_upload_into_folder_and_browse(client, auth):
    f = _folder(client, auth(1), "Học kỳ 1").json()["id"]
    assert _upload(client, auth(1), "trong-thu-muc.pdf", f).json()["folder_id"] == f
    _upload(client, auth(1), "o-goc.pdf")
    assert _names(client, auth(1), folder=f) == ["trong-thu-muc.pdf"]
    assert _names(client, auth(1), folder="root") == ["o-goc.pdf"]
    assert _names(client, auth(1)) == ["o-goc.pdf", "trong-thu-muc.pdf"]
    assert _names(client, auth(1), q="trong") == ["trong-thu-muc.pdf"]


# Người số 2 không xem, không sửa, không xóa, không bỏ tệp vào thư mục của người số 1 được.
def test_folder_idor_returns_404(client, auth):
    f = _folder(client, auth(1), "Của user 1").json()["id"]
    assert _upload(client, auth(2), "x.pdf", f).status_code == 404
    assert client.get("/", headers=auth(2), params={"folder": f}).status_code == 404
    assert _folder(client, auth(2), "con", f).status_code == 404
    assert client.patch(f"/folders/{f}", headers=auth(2), json={"name": "hack"}).status_code == 404
    assert client.delete(f"/folders/{f}", headers=auth(2)).status_code == 404
    doc = _upload(client, auth(2), "cua-user-2.pdf").json()["id"]
    assert client.patch(f"/{doc}", headers=auth(2), json={"folder_id": f}).status_code == 404


# Chuyển thư mục không làm thay đổi gì trong kho tệp.
def test_move_document_does_not_touch_storage(client, auth, fake_storage):
    f = _folder(client, auth(1), "Học kỳ 1").json()["id"]
    doc = _upload(client, auth(1), "bao-cao.pdf").json()["id"]
    keys_before = set(fake_storage)
    r = client.patch(f"/{doc}", headers=auth(1), json={"folder_id": f})
    assert r.status_code == 200
    assert r.json()["folder_id"] == f
    assert set(fake_storage) == keys_before
    assert client.patch(f"/{doc}", headers=auth(1), json={"folder_id": None}).json()["folder_id"] is None


# Đổi tên được, nhưng đổi thành tên đã có thì nhận 409.
def test_rename_folder(client, auth):
    a = _folder(client, auth(1), "Cũ").json()["id"]
    _folder(client, auth(1), "Đã có")
    r = client.patch(f"/folders/{a}", headers=auth(1), json={"name": "Mới"})
    assert r.status_code == 200
    assert r.json()["name"] == "Mới"
    assert client.patch(f"/folders/{a}", headers=auth(1), json={"name": "Đã có"}).status_code == 409


# Còn thư mục con hoặc còn tài liệu thì không xóa được, dọn trống rồi mới xóa được.
def test_delete_only_empty_folder(client, auth):
    parent = _folder(client, auth(1), "Cha").json()["id"]
    child = _folder(client, auth(1), "Con", parent).json()["id"]
    assert client.delete(f"/folders/{parent}", headers=auth(1)).status_code == 409
    doc = _upload(client, auth(1), "x.pdf", child).json()["id"]
    assert client.delete(f"/folders/{child}", headers=auth(1)).status_code == 409
    assert client.delete(f"/{doc}", headers=auth(1)).status_code == 204
    assert client.delete(f"/folders/{child}", headers=auth(1)).status_code == 204
    assert client.delete(f"/folders/{parent}", headers=auth(1)).status_code == 204
    assert client.get("/folders/", headers=auth(1)).json() == []
