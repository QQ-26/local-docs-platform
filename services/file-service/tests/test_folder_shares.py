"""Kiểm thử chia sẻ cả thư mục.

Người số 1 là chủ thư mục, người số 2 là người nhận, người số 3 là người ngoài.
"""

import pytest
from sqlalchemy import text

from app.database import engine


# Các hàm phụ: tạo thư mục, tải tệp lên, chia sẻ rồi mở đường dẫn, lấy danh sách.
def _folder(client, headers, name, parent_id=None):
    return client.post("/folders/", headers=headers, json={"name": name, "parent_id": parent_id}).json()["id"]


def _upload(client, headers, name, folder_id=None):
    data = {} if folder_id is None else {"folder_id": str(folder_id)}
    files = {"file": (name, b"noi dung", "application/octet-stream")}
    return client.post("/upload", headers=headers, files=files, data=data).json()["id"]


def _share(client, owner, folder_id, recipient):
    token = client.post(f"/folders/{folder_id}/share", headers=owner, json={"expires_days": 7}).json()["token"]
    r = client.post("/shared/open", headers=recipient, json={"token": token})
    assert r.status_code == 200, r.text
    return r.json()


def _browse(client, headers, **params):
    return client.get("/browse", headers=headers, params=params)


def _names(client, headers, **params):
    return [d["original_name"] for d in _browse(client, headers, **params).json()["items"]]


@pytest.fixture
# Dựng sẵn cây: thư mục cha có một tài liệu và một thư mục con, trong thư mục con có một tài liệu nữa.
def tree(client, auth):
    parent = _folder(client, auth(1), "Đồ án")
    child = _folder(client, auth(1), "Báo cáo", parent)
    top = _upload(client, auth(1), "de-cuong.docx", parent)
    deep = _upload(client, auth(1), "tuan-5.pdf", child)
    return {"parent": parent, "child": child, "top": top, "deep": deep}


# Mở đường dẫn thì thấy thư mục trong mục Được chia sẻ, xem được cả thư mục con và tải được tài liệu.
def test_recipient_browses_and_downloads(client, auth, tree):
    opened = _share(client, auth(1), tree["parent"], auth(2))
    share = opened["share_id"]
    assert (opened["kind"], opened["original_name"], opened["owner_username"]) == ("folder", "Đồ án", "user1")
    root = _browse(client, auth(2), view="shared").json()
    assert [(f["share_id"], f["name"]) for f in root["folders"]] == [(share, "Đồ án")]
    assert root["items"] == []
    # Con số ở ngoài tính cả tài liệu trong thư mục được chia sẻ, lọc theo loại thì hiện ra tài liệu đó.
    assert (root["total"], root["by_type"]["word"], root["by_type"]["pdf"]) == (0, 1, 1)
    assert _names(client, auth(2), view="shared", type="pdf") == ["tuan-5.pdf"]
    inside = _browse(client, auth(2), view="shared", share=share).json()
    assert [d["original_name"] for d in inside["items"]] == ["de-cuong.docx"]
    assert [f["name"] for f in inside["folders"]] == ["Báo cáo"]
    assert (inside["total"], inside["by_type"]["word"], inside["by_type"]["pdf"]) == (1, 1, 1)
    deep = _browse(client, auth(2), view="shared", share=share, folder=tree["child"]).json()
    assert [d["original_name"] for d in deep["items"]] == ["tuan-5.pdf"]
    assert [p["name"] for p in deep["path"]] == ["Đồ án", "Báo cáo"]
    assert (deep["by_type"]["word"], deep["by_type"]["pdf"]) == (0, 1)
    assert client.get(f"/shared/{share}/files/{tree['deep']}/download", headers=auth(2)).status_code == 200


# Tài liệu chủ thêm vào sau vẫn thấy được. Tài liệu bị xóa vào thùng rác thì không.
def test_folder_share_follows_changes(client, auth, tree):
    share = _share(client, auth(1), tree["parent"], auth(2))["share_id"]
    _upload(client, auth(1), "them-sau.pdf", tree["parent"])
    assert _names(client, auth(2), view="shared", share=share) == ["them-sau.pdf", "de-cuong.docx"]
    client.delete(f"/{tree['top']}", headers=auth(1))
    assert _names(client, auth(2), view="shared", share=share) == ["them-sau.pdf"]
    assert client.get(f"/shared/{share}/files/{tree['top']}/download", headers=auth(2)).status_code == 404


# Chia sẻ thư mục con thì người nhận không với được ra thư mục cha, tài liệu gốc hay thư mục khác.
def test_cannot_escape_shared_folder(client, auth, tree):
    share = _share(client, auth(1), tree["child"], auth(2))["share_id"]
    other = _folder(client, auth(1), "Riêng tư")
    secret = _upload(client, auth(1), "bi-mat.pdf", other)
    loose = _upload(client, auth(1), "o-goc.pdf")
    for folder in (tree["parent"], other):
        assert _browse(client, auth(2), view="shared", share=share, folder=folder).status_code == 404
    for doc in (tree["top"], secret, loose):
        assert client.get(f"/shared/{share}/files/{doc}/download", headers=auth(2)).status_code == 404
    assert _names(client, auth(2), q="bi mat") == []


# Người chưa mở đường dẫn thì không xem được. Người nhận không sửa, không xóa, không chia sẻ tiếp được.
def test_recipient_is_read_only_and_outsider_blocked(client, auth, tree):
    share = _share(client, auth(1), tree["parent"], auth(2))["share_id"]
    assert _browse(client, auth(3), view="shared", share=share).status_code == 404
    assert client.get(f"/shared/{share}/files/{tree['top']}/download", headers=auth(3)).status_code == 404
    assert client.delete(f"/{tree['top']}", headers=auth(2)).status_code == 404
    assert client.patch(f"/folders/{tree['parent']}", headers=auth(2), json={"name": "x"}).status_code == 404
    assert client.post(f"/folders/{tree['parent']}/share", headers=auth(2), json={}).status_code == 404
    assert client.delete(f"/folders/{tree['parent']}/share", headers=auth(2)).status_code == 404


# Ngừng chia sẻ hoặc hết hạn thì mất quyền ngay ở mọi cấp thư mục.
@pytest.mark.parametrize("way", ["stop", "expire"])
def test_access_ends_immediately(client, auth, tree, way):
    share = _share(client, auth(1), tree["parent"], auth(2))["share_id"]
    assert client.get("/folders/", headers=auth(1)).json()[1]["is_shared"] is True
    if way == "stop":
        assert client.delete(f"/folders/{tree['parent']}/share", headers=auth(1)).status_code == 204
    else:
        with engine.begin() as conn:
            conn.execute(text("UPDATE files.shares SET expires_at = now() - interval '1 minute'"))
    assert _browse(client, auth(2), view="shared").json()["folders"] == []
    assert _browse(client, auth(2), view="shared", share=share, folder=tree["child"]).status_code == 404
    assert client.get(f"/shared/{share}/files/{tree['deep']}/download", headers=auth(2)).status_code == 404
    assert _names(client, auth(2)) == []
    assert not any(f["is_shared"] for f in client.get("/folders/", headers=auth(1)).json())


# Trang chủ và tìm kiếm thấy cả tài liệu bên trong thư mục được chia sẻ, mỗi tài liệu chỉ hiện một lần
# dù được chia sẻ bằng nhiều đường dẫn.
def test_home_and_search_include_shared_folder_once(client, auth, tree):
    _share(client, auth(1), tree["parent"], auth(2))
    _share(client, auth(1), tree["child"], auth(2))
    token = client.post(f"/{tree['deep']}/share", headers=auth(1), json={}).json()["token"]
    client.post("/shared/open", headers=auth(2), json={"token": token})
    assert sorted(_names(client, auth(2))) == ["de-cuong.docx", "tuan-5.pdf"]
    assert sum(_browse(client, auth(2), view="shared").json()["by_type"].values()) == 2
    assert _names(client, auth(2), q="tuan 5") == ["tuan-5.pdf"]
    assert {f["name"] for f in _browse(client, auth(2)).json()["folders"]} == {"Đồ án", "Báo cáo"}


# Trang chủ chỉ đề xuất 5 thư mục, thư mục vừa có tài liệu mới đứng đầu.
def test_home_suggests_recent_folders(client, auth):
    ids = [_folder(client, auth(1), f"Thư mục {n}") for n in range(7)]
    _upload(client, auth(1), "moi.pdf", ids[0])
    names = [f["name"] for f in _browse(client, auth(1)).json()["folders"]]
    assert names == ["Thư mục 0", "Thư mục 6", "Thư mục 5", "Thư mục 4", "Thư mục 3"]


# Chủ tự mở đường dẫn thì không thành người nhận. Người nhận gỡ được khỏi danh sách. Xóa thư mục trống
# thì đường dẫn mất theo.
def test_owner_open_remove_and_delete(client, auth):
    folder = _folder(client, auth(1), "Trống")
    assert _share(client, auth(1), folder, auth(1))["is_owner"] is True
    assert _browse(client, auth(1), view="shared").json()["folders"] == []
    share = _share(client, auth(1), folder, auth(2))["share_id"]
    assert client.delete(f"/shared/{share}", headers=auth(2)).status_code == 204
    assert _browse(client, auth(2), view="shared").json()["folders"] == []
    assert client.delete(f"/folders/{folder}", headers=auth(1)).status_code == 204
    with engine.connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM files.shares")).scalar() == 0


# ---- Tải cả thư mục ----
# Chủ lấy được đủ cây: thư mục con, thư mục trống và mọi tài liệu. Tài liệu trong thùng rác thì không.
def test_owner_lists_whole_folder(client, auth, tree):
    _folder(client, auth(1), "Trống", tree["child"])
    _upload(client, auth(1), "ngoai-goc.pdf")
    trashed = _upload(client, auth(1), "da-xoa.pdf", tree["child"])
    client.delete(f"/{trashed}", headers=auth(1))
    data = client.get(f"/folders/{tree['parent']}/contents", headers=auth(1)).json()
    assert data["name"] == "Đồ án"
    assert sorted(data["folders"]) == ["Đồ án", "Đồ án/Báo cáo", "Đồ án/Báo cáo/Trống"]
    assert {(f["id"], f["folder"], f["original_name"]) for f in data["files"]} == {
        (tree["top"], "Đồ án", "de-cuong.docx"),
        (tree["deep"], "Đồ án/Báo cáo", "tuan-5.pdf"),
    }
    assert all(f["size_bytes"] == len(b"noi dung") for f in data["files"])
    # Người khác hỏi thì không thấy gì.
    assert client.get(f"/folders/{tree['parent']}/contents", headers=auth(2)).status_code == 404


# Người nhận lấy được cả thư mục hoặc riêng thư mục con. Đường đi không để lộ thư mục nằm phía trên.
def test_recipient_lists_shared_folder(client, auth, tree):
    share = _share(client, auth(1), tree["parent"], auth(2))["share_id"]
    whole = client.get(f"/shared/{share}/folders/{tree['parent']}/contents", headers=auth(2)).json()
    assert sorted(f["id"] for f in whole["files"]) == sorted([tree["top"], tree["deep"]])
    child = client.get(f"/shared/{share}/folders/{tree['child']}/contents", headers=auth(2)).json()
    assert child["folders"] == ["Báo cáo"]
    assert [(f["folder"], f["original_name"]) for f in child["files"]] == [("Báo cáo", "tuan-5.pdf")]


# Không lấy được thư mục ngoài phạm vi chia sẻ, người ngoài không lấy được, ngừng chia sẻ thì hết quyền.
def test_shared_folder_contents_is_protected(client, auth, tree):
    share = _share(client, auth(1), tree["child"], auth(2))["share_id"]
    inside = f"/shared/{share}/folders/{tree['child']}/contents"
    assert client.get(inside, headers=auth(2)).status_code == 200
    assert client.get(f"/shared/{share}/folders/{tree['parent']}/contents", headers=auth(2)).status_code == 404
    assert client.get(inside, headers=auth(3)).status_code == 404
    client.delete(f"/folders/{tree['child']}/share", headers=auth(1))
    assert client.get(inside, headers=auth(2)).status_code == 404
