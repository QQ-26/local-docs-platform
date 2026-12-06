from app.config import settings


def _upload(client, headers, name="bao-cao.pdf", content=b"%PDF-1.4 noi dung thu", ctype="application/pdf"):
    return client.post("/upload", headers=headers, files={"file": (name, content, ctype)})


def test_upload_success(client, auth, fake_storage):
    r = _upload(client, auth(1))
    assert r.status_code == 201
    body = r.json()
    assert body["status"] == "ready"
    assert body["original_name"] == "bao-cao.pdf"
    key = next(iter(fake_storage))
    assert key.startswith("u1/") and key.endswith(".pdf")  # tên lưu trữ an toàn, không dùng tên gốc


def test_upload_without_token(client):
    assert _upload(client, {}).status_code == 401


def test_upload_too_large(client, auth, monkeypatch):
    monkeypatch.setattr(settings, "max_upload_mb", 1)
    r = _upload(client, auth(1), content=b"x" * (1024 * 1024 + 1))
    assert r.status_code == 413


def test_upload_wrong_extension(client, auth):
    r = _upload(client, auth(1), name="virus.exe", ctype="application/octet-stream")
    assert r.status_code == 415


def test_list_only_own_documents(client, auth):
    _upload(client, auth(1), name="cua-user-1.pdf")
    _upload(client, auth(2), name="cua-user-2.pdf")
    r = client.get("/", headers=auth(1))
    assert r.status_code == 200
    assert [d["original_name"] for d in r.json()["items"]] == ["cua-user-1.pdf"]


def test_idor_returns_404(client, auth):
    doc_id = _upload(client, auth(1)).json()["id"]
    assert client.get(f"/{doc_id}/download", headers=auth(2)).status_code == 404
    assert client.delete(f"/{doc_id}", headers=auth(2)).status_code == 404


def test_download_returns_presigned_url(client, auth):
    doc_id = _upload(client, auth(1)).json()["id"]
    r = client.get(f"/{doc_id}/download", headers=auth(1))
    assert r.status_code == 200
    assert r.json()["download_url"].startswith("http://localhost:9000/")


def test_delete_removes_everywhere(client, auth, fake_storage):
    doc_id = _upload(client, auth(1)).json()["id"]
    assert client.delete(f"/{doc_id}", headers=auth(1)).status_code == 204
    assert fake_storage == {}
    assert client.get("/", headers=auth(1)).json()["total"] == 0
