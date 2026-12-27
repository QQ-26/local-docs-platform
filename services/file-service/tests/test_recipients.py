"""Kiểm thử ngừng chia sẻ với từng người nhận.

Người số 1 là chủ. Người số 2 và số 3 cùng nhận, rồi chủ ngừng chia sẻ với riêng người số 2.
"""

import pytest


# Dựng sẵn một tài liệu nằm trong một thư mục. Mỗi bài chạy hai lần, một lần chia sẻ tài liệu và một lần
# chia sẻ cả thư mục. url là địa chỉ của thứ được chia sẻ.
@pytest.fixture(params=["document", "folder"])
def shared(client, auth, request):
    folder = client.post("/folders/", headers=auth(1), json={"name": "Đồ án", "parent_id": None}).json()["id"]
    files = {"file": ("bao-cao.pdf", b"%PDF-1.4 noi dung", "application/pdf")}
    doc = client.post("/upload", headers=auth(1), files=files, data={"folder_id": str(folder)}).json()["id"]
    return {"url": f"/{doc}" if request.param == "document" else f"/folders/{folder}", "doc": doc}


# Các hàm phụ: chủ tạo đường dẫn, người nhận mở, người nhận thấy gì, chủ xem danh sách người nhận.
def _link(client, auth, shared):
    return client.post(f"{shared['url']}/share", headers=auth(1), json={}).json()["token"]


def _open(client, headers, token):
    return client.post("/shared/open", headers=headers, json={"token": token})


def _sees(client, headers):
    page = client.get("/browse", headers=headers, params={"view": "home"}).json()
    return [d["original_name"] for d in page["items"]]


def _recipients(client, auth, shared):
    rows = client.get(f"{shared['url']}/recipients", headers=auth(1)).json()
    return [(r["username"], r["blocked"]) for r in rows]


def _download_url(shared, share_id):
    inside = "" if shared["url"] == f"/{shared['doc']}" else f"/files/{shared['doc']}"
    return f"/shared/{share_id}{inside}/download"


# Ngừng với người số 2 thì người đó mất quyền ngay, người số 3 vẫn xem và tải được.
def test_stop_one_recipient_only(client, auth, shared):
    token = _link(client, auth, shared)
    share_id = _open(client, auth(2), token).json()["share_id"]
    _open(client, auth(3), token)
    assert _recipients(client, auth, shared) == [("user2", False), ("user3", False)]

    assert client.delete(f"{shared['url']}/recipients/2", headers=auth(1)).status_code == 204
    assert _recipients(client, auth, shared) == [("user2", True), ("user3", False)]
    assert _sees(client, auth(2)) == []
    assert _sees(client, auth(3)) == ["bao-cao.pdf"]
    shared_view = client.get("/browse", headers=auth(2), params={"view": "shared"}).json()
    assert (shared_view["items"], shared_view["folders"]) == ([], [])
    assert client.get("/shared/", headers=auth(2)).json() == []
    assert client.get(_download_url(shared, share_id), headers=auth(2)).status_code == 404
    assert client.get(_download_url(shared, share_id), headers=auth(3)).status_code == 200


# Người đã bị ngừng không vào lại được bằng đường dẫn cũ, đường dẫn khác hay đường dẫn mới tạo, cũng không
# tự xóa được dấu vết để mở lại.
def test_stopped_recipient_cannot_come_back(client, auth, shared):
    first, second = _link(client, auth, shared), _link(client, auth, shared)
    share_id = _open(client, auth(2), first).json()["share_id"]
    client.delete(f"{shared['url']}/recipients/2", headers=auth(1))
    assert client.delete(f"/shared/{share_id}", headers=auth(2)).status_code == 404
    for token in (first, second, _link(client, auth, shared)):
        assert _open(client, auth(2), token).status_code == 404
    assert _open(client, auth(3), second).status_code == 200


# Chủ đổi ý thì cho phép lại, người nhận thấy tài liệu ngay mà không cần đường dẫn mới.
def test_owner_can_restore_recipient(client, auth, shared):
    token = _link(client, auth, shared)
    _open(client, auth(2), token)
    client.delete(f"{shared['url']}/recipients/2", headers=auth(1))
    assert client.post(f"{shared['url']}/recipients/2/restore", headers=auth(1)).status_code == 204
    assert _recipients(client, auth, shared) == [("user2", False)]
    assert _sees(client, auth(2)) == ["bao-cao.pdf"]
    assert _open(client, auth(2), token).status_code == 200


# Chỉ chủ mới xem và sửa được danh sách người nhận. Tài khoản chưa mở đường dẫn thì báo 404.
def test_only_owner_manages_recipients(client, auth, shared):
    _open(client, auth(2), _link(client, auth, shared))
    for user in (2, 3):
        assert client.get(f"{shared['url']}/recipients", headers=auth(user)).status_code == 404
        assert client.delete(f"{shared['url']}/recipients/2", headers=auth(user)).status_code == 404
        assert client.post(f"{shared['url']}/recipients/2/restore", headers=auth(user)).status_code == 404
    assert client.delete(f"{shared['url']}/recipients/3", headers=auth(1)).status_code == 404
    assert _sees(client, auth(2)) == ["bao-cao.pdf"]


# Mở nhiều đường dẫn vẫn chỉ là một dòng. Ngừng chia sẻ với mọi người thì danh sách trống.
def test_list_has_one_row_per_account(client, auth, shared):
    for _ in range(2):
        _open(client, auth(2), _link(client, auth, shared))
    assert _recipients(client, auth, shared) == [("user2", False)]
    client.delete(f"{shared['url']}/share", headers=auth(1))
    assert _recipients(client, auth, shared) == []
