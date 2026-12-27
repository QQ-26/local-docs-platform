"""Kiểm thử tìm kiếm theo tên và lọc theo loại tệp."""


# Hàm phụ tải tệp lên. Cố ý gửi loại tệp chung chung để thấy máy chủ tự suy ra loại từ đuôi.
def _upload(client, headers, name):
    return client.post("/upload", headers=headers, files={"file": (name, b"noi dung thu", "application/octet-stream")})


# Hàm phụ gọi danh sách rồi chỉ lấy tên tệp.
def _names(client, headers, **params):
    r = client.get("/", headers=headers, params=params)
    assert r.status_code == 200
    return sorted(d["original_name"] for d in r.json()["items"])


# Tìm không phân biệt hoa thường, có dấu hay không dấu, gạch nối hay gạch dưới. Chỉ gõ khoảng trắng
# thì coi như không tìm.
def test_search_ignores_case_diacritics_and_separators(client, auth):
    _upload(client, auth(1), "Báo cáo Đồ án.pdf")
    _upload(client, auth(1), "bao-cao_tuan-1.docx")
    _upload(client, auth(1), "ke-hoach.xlsx")
    assert _names(client, auth(1), q="bao cao") == ["Báo cáo Đồ án.pdf", "bao-cao_tuan-1.docx"]
    assert _names(client, auth(1), q="ĐỒ ÁN") == ["Báo cáo Đồ án.pdf"]
    assert _names(client, auth(1), q="tuan 1") == ["bao-cao_tuan-1.docx"]
    assert len(_names(client, auth(1), q="   ")) == 3


# Gõ dấu % chỉ ra tệp có dấu % trong tên, không phải ra tất cả.
def test_search_escapes_wildcards(client, auth):
    _upload(client, auth(1), "tang-truong-100%.xlsx")
    _upload(client, auth(1), "ke-hoach.docx")
    assert _names(client, auth(1), q="%") == ["tang-truong-100%.xlsx"]


# Không tìm thấy tài liệu của người khác.
def test_search_only_own_documents(client, auth):
    _upload(client, auth(1), "bi-mat-cua-user-1.pdf")
    assert _names(client, auth(2), q="bi mat") == []


# Lọc đúng nhóm, kể cả khi đuôi tệp viết hoa.
def test_filter_by_type(client, auth):
    for name in ["a.pdf", "b.docx", "c.doc", "d.xlsx", "e.csv", "f.pptx", "g.png", "h.JPG", "i.zip"]:
        assert _upload(client, auth(1), name).status_code == 201
    assert _names(client, auth(1), type="word") == ["b.docx", "c.doc"]
    assert _names(client, auth(1), type="excel") == ["d.xlsx", "e.csv"]
    assert _names(client, auth(1), type="image") == ["g.png", "h.JPG"]
    assert _names(client, auth(1), type="other") == ["i.zip"]


# Loại không có trong danh sách thì nhận 422.
def test_filter_invalid_type(client, auth):
    assert client.get("/", headers=auth(1), params={"type": "video"}).status_code == 422


# Vừa tìm vừa lọc vừa chia trang. Tổng số phải đếm theo đúng bộ lọc.
def test_search_and_filter_combined_with_paging(client, auth):
    for i in range(3):
        _upload(client, auth(1), f"bao-cao-{i}.pdf")
    _upload(client, auth(1), "bao-cao-tong-hop.docx")
    body = client.get("/", headers=auth(1), params={"q": "bao cao", "type": "pdf", "size": 2}).json()
    assert body["total"] == 3
    assert len(body["items"]) == 2


# Đếm đúng số tài liệu từng nhóm và không đếm của người khác.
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
