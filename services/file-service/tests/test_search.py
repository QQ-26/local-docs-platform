"""v3.3 — Tuần 3, Ngày 10: tìm kiếm theo tên + lọc theo loại."""


def _upload(client, headers, name):
    # Loại file do SERVER suy ra từ đuôi — content-type trình duyệt gửi lên không quan trọng
    return client.post("/upload", headers=headers, files={"file": (name, b"noi dung thu", "application/octet-stream")})


def _names(client, headers, **params):
    r = client.get("/", headers=headers, params=params)
    assert r.status_code == 200
    return sorted(d["original_name"] for d in r.json()["items"])


def test_search_ignores_case_diacritics_and_separators(client, auth):
    _upload(client, auth(1), "Báo cáo Đồ án.pdf")
    _upload(client, auth(1), "bao-cao_tuan-1.docx")
    _upload(client, auth(1), "ke-hoach.xlsx")
    assert _names(client, auth(1), q="bao cao") == ["Báo cáo Đồ án.pdf", "bao-cao_tuan-1.docx"]
    assert _names(client, auth(1), q="ĐỒ ÁN") == ["Báo cáo Đồ án.pdf"]
    assert _names(client, auth(1), q="tuan 1") == ["bao-cao_tuan-1.docx"]
    assert len(_names(client, auth(1), q="   ")) == 3  # chỉ có khoảng trắng = không lọc


def test_search_escapes_wildcards(client, auth):
    _upload(client, auth(1), "tang-truong-100%.xlsx")
    _upload(client, auth(1), "ke-hoach.docx")
    # Không thoát ký tự: mẫu thành LIKE '%%%' → khớp MỌI tài liệu
    assert _names(client, auth(1), q="%") == ["tang-truong-100%.xlsx"]


def test_search_only_own_documents(client, auth):
    _upload(client, auth(1), "bi-mat-cua-user-1.pdf")
    assert _names(client, auth(2), q="bi mat") == []


def test_filter_by_type(client, auth):
    for name in ["a.pdf", "b.docx", "c.doc", "d.xlsx", "e.csv", "f.pptx", "g.png", "h.JPG", "i.zip"]:
        assert _upload(client, auth(1), name).status_code == 201
    assert _names(client, auth(1), type="word") == ["b.docx", "c.doc"]
    assert _names(client, auth(1), type="excel") == ["d.xlsx", "e.csv"]
    assert _names(client, auth(1), type="image") == ["g.png", "h.JPG"]  # đuôi viết hoa vẫn đúng nhóm
    assert _names(client, auth(1), type="other") == ["i.zip"]


def test_filter_invalid_type(client, auth):
    assert client.get("/", headers=auth(1), params={"type": "video"}).status_code == 422


def test_search_and_filter_combined_with_paging(client, auth):
    for i in range(3):
        _upload(client, auth(1), f"bao-cao-{i}.pdf")
    _upload(client, auth(1), "bao-cao-tong-hop.docx")
    body = client.get("/", headers=auth(1), params={"q": "bao cao", "type": "pdf", "size": 2}).json()
    assert body["total"] == 3  # total đếm theo ĐÚNG bộ lọc, không phải toàn bộ kho
    assert len(body["items"]) == 2


def test_stats(client, auth):
    for name in ["a.pdf", "b.pdf", "c.docx"]:
        _upload(client, auth(1), name)
    _upload(client, auth(2), "cua-nguoi-khac.pdf")
    r = client.get("/stats", headers=auth(1))
    assert r.status_code == 200
    assert r.json() == {
        "total": 3,
        "by_type": {"pdf": 2, "word": 1, "excel": 0, "powerpoint": 0, "image": 0, "other": 0},
    }
