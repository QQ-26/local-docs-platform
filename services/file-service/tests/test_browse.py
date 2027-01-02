"""Kiểm thử danh sách của trang chính: gộp hai nguồn, tìm, lọc, sắp xếp, chia trang."""


# Các hàm phụ: tải tệp lên, chia sẻ cho người khác, lấy tên các tài liệu theo đúng thứ tự.
def _upload(client, headers, name, folder_id=None):
    data = {} if folder_id is None else {"folder_id": str(folder_id)}
    files = {"file": (name, b"noi dung", "application/octet-stream")}
    return client.post("/upload", headers=headers, files=files, data=data).json()["id"]


def _share(client, owner, doc_id, recipient):
    token = client.post(f"/{doc_id}/share", headers=owner, json={"expires_days": 7}).json()["token"]
    client.post("/shared/open", headers=recipient, json={"token": token})


def _browse(client, headers, **params):
    r = client.get("/browse", headers=headers, params=params)
    assert r.status_code == 200, r.text
    return r.json()


def _names(client, headers, **params):
    return [d["original_name"] for d in _browse(client, headers, **params)["items"]]


# Trang chủ gộp tài liệu của mình, kể cả trong thư mục, với tài liệu được chia sẻ, và cho biết của ai.
def test_home_merges_own_and_shared(client, auth):
    folder = client.post("/folders/", headers=auth(1), json={"name": "A"}).json()["id"]
    _upload(client, auth(1), "cua-toi.pdf", folder)
    _share(client, auth(2), _upload(client, auth(2), "cua-ban.docx"), auth(1))
    _upload(client, auth(2), "rieng-cua-ban.pdf")
    data = _browse(client, auth(1))
    assert data["total"] == 2
    shared, own = data["items"]
    assert (shared["original_name"], shared["kind"], shared["owner_username"]) == ("cua-ban.docx", "shared", "user2")
    assert shared["share_id"] and shared["expires_at"] and shared["id"] is None and shared["folder_id"] is None
    assert (own["original_name"], own["kind"], own["owner_username"]) == ("cua-toi.pdf", "own", None)
    assert own["folder_id"] == folder


# Tìm kiếm quét cả hai nguồn, gõ không dấu vẫn ra.
def test_search_covers_own_and_shared(client, auth):
    _upload(client, auth(1), "Báo cáo của tôi.pdf")
    _share(client, auth(2), _upload(client, auth(2), "Báo cáo của bạn.pdf"), auth(1))
    _upload(client, auth(1), "Khác.txt")
    assert set(_names(client, auth(1), q="bao cao")) == {"Báo cáo của tôi.pdf", "Báo cáo của bạn.pdf"}


# Mỗi mục chỉ hiện đúng phần của mình, mục nào cũng lọc và đếm theo loại được.
def test_views_filter_and_count(client, auth):
    _upload(client, auth(1), "a.pdf")
    client.delete(f"/{_upload(client, auth(1), 'rac.pdf')}", headers=auth(1))
    client.delete(f"/{_upload(client, auth(1), 'rac.txt')}", headers=auth(1))
    for name in ("b.pdf", "b.docx"):
        _share(client, auth(2), _upload(client, auth(2), name), auth(1))
    assert _names(client, auth(1), view="mine") == ["a.pdf"]
    assert _names(client, auth(1), view="shared", type="word") == ["b.docx"]
    assert _names(client, auth(1), view="trash", type="other") == ["rac.txt"]
    counts = _browse(client, auth(1), view="shared", type="word")
    assert counts["total"] == 1
    assert counts["by_type"]["pdf"] == 1 and counts["by_type"]["word"] == 1


# Sắp xếp hai chiều theo thời gian. Lật từng trang phải ra đủ, không trùng, không sót.
def test_sort_and_pages(client, auth):
    _upload(client, auth(1), "1.pdf")
    _share(client, auth(2), _upload(client, auth(2), "2.pdf"), auth(1))
    _upload(client, auth(1), "3.pdf")
    assert _names(client, auth(1)) == ["3.pdf", "2.pdf", "1.pdf"]
    assert _names(client, auth(1), sort="oldest") == ["1.pdf", "2.pdf", "3.pdf"]
    pages = [_names(client, auth(1), page=n, size=1) for n in (1, 2, 3, 4)]
    assert pages == [["3.pdf"], ["2.pdf"], ["1.pdf"], []]
    assert client.get("/browse", headers=auth(1), params={"sort": "lung-tung"}).status_code == 422


# Mục Tài liệu của tôi xem được từng thư mục, thư mục của người khác thì trả 404. Con số theo loại tính cả
# tài liệu trong thư mục con ở mọi cấp, và lọc theo loại thì ra đủ số tài liệu đó.
def test_mine_by_folder(client, auth):
    folder = client.post("/folders/", headers=auth(1), json={"name": "A"}).json()["id"]
    _upload(client, auth(1), "goc.pdf")
    _upload(client, auth(1), "trong.pdf", folder)
    assert _names(client, auth(1), view="mine", folder="root") == ["goc.pdf"]
    assert _names(client, auth(1), view="mine", folder=folder) == ["trong.pdf"]
    child = client.post("/folders/", headers=auth(1), json={"name": "B", "parent_id": folder}).json()["id"]
    _upload(client, auth(1), "sau.docx", child)
    client.delete(f"/{_upload(client, auth(1), 'rac.pdf', child)}", headers=auth(1))
    _upload(client, auth(2), "cua-nguoi-khac.pdf")
    for place, here, pdf, word in (("root", 1, 2, 1), (folder, 1, 1, 1), (child, 1, 0, 1)):
        data = _browse(client, auth(1), view="mine", folder=place)
        assert (data["total"], data["by_type"]["pdf"], data["by_type"]["word"]) == (here, pdf, word)
    assert _names(client, auth(1), view="mine", folder="root", type="pdf") == ["trong.pdf", "goc.pdf"]
    assert _names(client, auth(1), view="mine", folder="root", type="word") == ["sau.docx"]
    assert _names(client, auth(1), view="mine", folder=child, type="pdf") == []
    assert client.get("/browse", headers=auth(2), params={"view": "mine", "folder": folder}).status_code == 404


# Chủ ngừng chia sẻ thì tài liệu biến khỏi Trang chủ của người nhận ngay.
def test_stopped_share_leaves_home(client, auth):
    doc = _upload(client, auth(2), "b.pdf")
    _share(client, auth(2), doc, auth(1))
    assert _browse(client, auth(2))["items"][0]["is_shared"] is True
    client.delete(f"/{doc}/share", headers=auth(2))
    assert _names(client, auth(1)) == []
    assert _browse(client, auth(2))["items"][0]["is_shared"] is False
    assert client.get("/browse").status_code == 401
