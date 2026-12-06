#!/usr/bin/env python3
"""Smoke test end-to-end cho Local Docs Platform.

Chỉ dùng thư viện chuẩn của Python → chạy được trên Windows, Linux và GitHub Actions.
Cách dùng:  python scripts/smoke_test.py --base http://localhost:8088 --mailpit http://localhost:8025
"""
import argparse
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid


class SmokeError(Exception):
    pass


def http(method, url, *, json_body=None, data=None, headers=None, timeout=15):
    hdrs = dict(headers or {})
    if json_body is not None:
        data = json.dumps(json_body).encode("utf-8")
        hdrs["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, method=method, headers=hdrs)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, resp.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def multipart(field, filename, content, content_type):
    boundary = uuid.uuid4().hex
    head = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="{field}"; filename="{filename}"\r\n'
        f"Content-Type: {content_type}\r\n\r\n"
    ).encode("utf-8")
    tail = f"\r\n--{boundary}--\r\n".encode("utf-8")
    return head + content + tail, f"multipart/form-data; boundary={boundary}"


def expect(cond, msg):
    if not cond:
        raise SmokeError(msg)


def token_from_mailpit(mailpit, email, timeout=15):
    """Tuần 3 – Ngày 8: đọc email mới nhất gửi tới `email` qua API của Mailpit, lấy token trong link."""
    query = urllib.parse.quote(f'to:"{email}"')
    deadline = time.time() + timeout
    while time.time() < deadline:
        code, body = http("GET", f"{mailpit}/api/v1/search?query={query}")
        messages = (json.loads(body).get("messages") or []) if code == 200 else []
        if messages:
            code, body = http("GET", f"{mailpit}/api/v1/message/{messages[0]['ID']}")  # mới nhất đứng đầu
            match = re.search(r"token=([A-Za-z0-9_-]+)", json.loads(body)["Text"])
            expect(match, "email khong chua link co token")
            return match.group(1)
        time.sleep(1)
    raise SmokeError(f"khong thay email gui toi {email} trong Mailpit sau {timeout} giay")


def run(base, mailpit):
    step = 0

    def ok(msg):
        nonlocal step
        step += 1
        print(f"[OK] {step:>2}. {msg}")

    # 1-2. Chờ 2 service READY (tối đa 60 giây mỗi service)
    for svc in ("auth", "files"):
        deadline = time.time() + 60
        while True:
            code, _ = http("GET", f"{base}/api/{svc}/health/ready")
            if code == 200:
                break
            if time.time() > deadline:
                raise SmokeError(f"{svc}-service khong READY sau 60 giay (ma {code})")
            time.sleep(2)
        ok(f"{svc}-service READY")

    # 3. Đăng ký user ngẫu nhiên
    user, pw = f"smoke_{uuid.uuid4().hex[:8]}", "SmokeTest123"
    code, body = http("POST", f"{base}/api/auth/register",
                      json_body={"username": user, "email": f"{user}@demo.vn", "password": pw})
    expect(code == 201, f"register tra ve {code}: {body[:200]!r}")
    ok(f"Dang ky user {user}")

    # 4. Tuần 3 – Ngày 8: chưa xác nhận email → 403; đọc email trong Mailpit, "bấm" link xác nhận
    code, _ = http("POST", f"{base}/api/auth/login", json_body={"username": user, "password": pw})
    expect(code == 403, f"login truoc khi xac nhan email tra ve {code}, mong doi 403")
    token = token_from_mailpit(mailpit, f"{user}@demo.vn")
    code, body = http("POST", f"{base}/api/auth/verify-email", json_body={"token": token})
    expect(code == 200, f"verify-email tra ve {code}: {body[:200]!r}")
    ok("Xac nhan email qua link trong Mailpit (truoc do login = 403)")

    # 5. Đăng nhập
    code, body = http("POST", f"{base}/api/auth/login", json_body={"username": user, "password": pw})
    expect(code == 200, f"login tra ve {code}")
    auth = {"Authorization": f"Bearer {json.loads(body)['access_token']}"}
    ok("Dang nhap, nhan JWT")

    # 6. /me
    code, body = http("GET", f"{base}/api/auth/me", headers=auth)
    expect(code == 200 and json.loads(body)["username"] == user, f"/me tra ve {code}")
    ok("/me tra dung user")

    # 7. Upload
    content = f"smoke test {uuid.uuid4()}".encode()
    data, ctype = multipart("file", "smoke.txt", content, "text/plain")
    code, body = http("POST", f"{base}/api/files/upload", data=data, headers={**auth, "Content-Type": ctype})
    expect(code == 201, f"upload tra ve {code}: {body[:200]!r}")
    doc_id = json.loads(body)["id"]
    ok(f"Upload file (id={doc_id})")

    # 8. Danh sách
    code, body = http("GET", f"{base}/api/files/", headers=auth)
    expect(code == 200 and any(d["id"] == doc_id for d in json.loads(body)["items"]), "danh sach khong co file vua upload")
    ok("Danh sach co file vua upload")

    # 9. Tải qua presigned URL và so sánh nội dung
    code, body = http("GET", f"{base}/api/files/{doc_id}/download", headers=auth)
    expect(code == 200, f"download tra ve {code}")
    code, downloaded = http("GET", json.loads(body)["download_url"])
    expect(code == 200 and downloaded == content, f"tai qua presigned URL that bai (ma {code})")
    ok("Tai file qua presigned URL - noi dung khop")

    # 10. Xóa
    code, _ = http("DELETE", f"{base}/api/files/{doc_id}", headers=auth)
    expect(code == 204, f"delete tra ve {code}")
    code, body = http("GET", f"{base}/api/files/", headers=auth)
    expect(all(d["id"] != doc_id for d in json.loads(body)["items"]), "file van con sau khi xoa")
    ok("Xoa file")

    # 11. Không token → 401
    code, _ = http("GET", f"{base}/api/files/")
    expect(code == 401, f"goi khong token tra ve {code}, mong doi 401")
    ok("Goi API khong token bi tu choi (401)")


def main():
    parser = argparse.ArgumentParser(description="Smoke test end-to-end")
    parser.add_argument("--base", default="http://localhost:8088")
    parser.add_argument("--mailpit", default="http://localhost:8025", help="hop thu web Mailpit (Tuan 3 - Ngay 8)")
    args = parser.parse_args()
    try:
        run(args.base.rstrip("/"), args.mailpit.rstrip("/"))
    except (SmokeError, urllib.error.URLError, KeyError, ValueError) as exc:
        print(f"[FAIL] {exc}")
        sys.exit(1)
    print("\nSMOKE TEST PASSED")


if __name__ == "__main__":
    main()
