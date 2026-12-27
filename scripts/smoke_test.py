"""Kiểm thử từ đầu đến cuối trên hệ thống đang chạy thật.

Script đóng vai một người dùng: đăng ký, đọc email, xác nhận, đăng nhập, tải tệp lên, tải
xuống, xóa. Đủ 11 bước đều [OK] thì hệ thống chạy tốt.

Cách dùng: python scripts/smoke_test.py

Chỉ dùng thư viện có sẵn của Python nên không phải cài thêm gì.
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


# Loại lỗi riêng, báo rằng một bước kiểm thử không đạt.
class SmokeError(Exception):
    pass


# Gửi một yêu cầu tới máy chủ rồi trả về mã kết quả và nội dung. Mã lỗi như 401 hay 404 cũng được trả
# về bình thường để ta so sánh, không làm dừng chương trình.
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


# Đóng gói một tệp theo đúng khuôn mà trình duyệt dùng khi tải tệp lên.
def multipart(field, filename, content, content_type):
    boundary = uuid.uuid4().hex
    head = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="{field}"; filename="{filename}"\r\n'
        f"Content-Type: {content_type}\r\n\r\n"
    ).encode("utf-8")
    tail = f"\r\n--{boundary}--\r\n".encode("utf-8")
    return head + content + tail, f"multipart/form-data; boundary={boundary}"


# Điều kiện không đúng thì báo hỏng kèm lời giải thích.
def expect(cond, msg):
    if not cond:
        raise SmokeError(msg)


def token_from_mailpit(mailpit, email, timeout=15):
    """Mở hộp thư Mailpit, tìm thư mới nhất gửi tới địa chỉ này rồi lấy mã trong đường dẫn. Thư có thể
    tới chậm nên thử lại mỗi giây, tối đa 15 giây.
    """
    query = urllib.parse.quote(f'to:"{email}"')
    deadline = time.time() + timeout
    while time.time() < deadline:
        code, body = http("GET", f"{mailpit}/api/v1/search?query={query}")
        messages = (json.loads(body).get("messages") or []) if code == 200 else []
        if messages:
            # Thư mới nhất đứng đầu danh sách.
            code, body = http("GET", f"{mailpit}/api/v1/message/{messages[0]['ID']}")
            match = re.search(r"token=([A-Za-z0-9_-]+)", json.loads(body)["Text"])
            expect(match, "email khong chua link co token")
            return match.group(1)
        time.sleep(1)
    raise SmokeError(f"khong thay email gui toi {email} trong Mailpit sau {timeout} giay")


# Toàn bộ 11 bước kiểm thử nằm trong hàm này. Hàm ok bên trong đếm số bước và in dòng [OK].
def run(base, mailpit):
    step = 0

    def ok(msg):
        nonlocal step
        step += 1
        print(f"[OK] {step:>2}. {msg}")

    # Bước 1 và 2: chờ hai dịch vụ sẵn sàng, mỗi dịch vụ tối đa 60 giây.
    for prefix, name in (("auth", "auth-service"), ("files", "file-service")):
        deadline = time.time() + 60
        while True:
            code, _ = http("GET", f"{base}/api/{prefix}/health/ready")
            if code == 200:
                break
            if time.time() > deadline:
                raise SmokeError(f"{name} khong READY sau 60 giay (ma {code})")
            time.sleep(2)
        ok(f"{name} READY")

    # Bước 3: đăng ký một tài khoản có tên ngẫu nhiên để không trùng lần chạy trước.
    user, pw = f"smoke_{uuid.uuid4().hex[:8]}", "SmokeTest123"
    code, body = http("POST", f"{base}/api/auth/register",
                      json_body={"username": user, "email": f"{user}@demo.vn", "password": pw})
    expect(code == 201, f"register tra ve {code}: {body[:200]!r}")
    ok(f"Dang ky user {user}")

    # Bước 4: chưa xác nhận email thì đăng nhập phải bị từ chối với mã 403. Sau đó đọc thư và xác
    # nhận.
    code, _ = http("POST", f"{base}/api/auth/login", json_body={"username": user, "password": pw})
    expect(code == 403, f"login truoc khi xac nhan email tra ve {code}, mong doi 403")
    token = token_from_mailpit(mailpit, f"{user}@demo.vn")
    code, body = http("POST", f"{base}/api/auth/verify-email", json_body={"token": token})
    expect(code == 200, f"verify-email tra ve {code}: {body[:200]!r}")
    ok("Xac nhan email qua link trong Mailpit (truoc do login = 403)")

    # Bước 5: đăng nhập và nhận vé. Vé được gắn vào phần đầu của mọi yêu cầu sau.
    code, body = http("POST", f"{base}/api/auth/login", json_body={"username": user, "password": pw})
    expect(code == 200, f"login tra ve {code}")
    auth = {"Authorization": f"Bearer {json.loads(body)['access_token']}"}
    ok("Dang nhap, nhan JWT")

    # Bước 6: hỏi hệ thống tôi là ai, câu trả lời phải đúng tên vừa đăng ký.
    code, body = http("GET", f"{base}/api/auth/me", headers=auth)
    expect(code == 200 and json.loads(body)["username"] == user, f"/me tra ve {code}")
    ok("/me tra dung user")

    # Bước 7: tải lên một tệp có nội dung ngẫu nhiên.
    content = f"smoke test {uuid.uuid4()}".encode()
    data, ctype = multipart("file", "smoke.txt", content, "text/plain")
    code, body = http("POST", f"{base}/api/files/upload", data=data, headers={**auth, "Content-Type": ctype})
    expect(code == 201, f"upload tra ve {code}: {body[:200]!r}")
    doc_id = json.loads(body)["id"]
    ok(f"Upload file (id={doc_id})")

    # Bước 8: tệp vừa tải phải có trong danh sách.
    code, body = http("GET", f"{base}/api/files/", headers=auth)
    expect(code == 200 and any(d["id"] == doc_id for d in json.loads(body)["items"]), "danh sach thieu file vua upload")
    ok("Danh sach co file vua upload")

    # Bước 9: xin đường dẫn tải, tải về và so nội dung có giống hệt lúc đầu không.
    code, body = http("GET", f"{base}/api/files/{doc_id}/download", headers=auth)
    expect(code == 200, f"download tra ve {code}")
    code, downloaded = http("GET", json.loads(body)["download_url"])
    expect(code == 200 and downloaded == content, f"tai qua presigned URL that bai (ma {code})")
    ok("Tai file qua presigned URL - noi dung khop")

    # Bước 10: xóa tệp, danh sách không còn tệp đó nữa. Sau đó xóa vĩnh viễn khỏi thùng rác.
    code, _ = http("DELETE", f"{base}/api/files/{doc_id}", headers=auth)
    expect(code == 204, f"delete tra ve {code}")
    code, body = http("GET", f"{base}/api/files/", headers=auth)
    expect(all(d["id"] != doc_id for d in json.loads(body)["items"]), "file van con sau khi xoa")
    code, _ = http("DELETE", f"{base}/api/files/trash/{doc_id}", headers=auth)
    expect(code == 204, f"xoa vinh vien tra ve {code}")
    ok("Xoa file")

    # Bước 11: không có vé thì phải bị từ chối với mã 401.
    code, _ = http("GET", f"{base}/api/files/")
    expect(code == 401, f"goi khong token tra ve {code}, mong doi 401")
    ok("Goi API khong token bi tu choi (401)")


# Điểm bắt đầu: đọc địa chỉ người dùng gõ vào, chạy kiểm thử, in kết quả. Hỏng thì thoát với mã 1 để
# GitHub biết là không đạt.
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
