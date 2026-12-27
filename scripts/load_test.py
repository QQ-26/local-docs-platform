"""Gửi thật nhiều yêu cầu cùng lúc để xem hệ thống phản ứng ra sao.

Xem giới hạn tốc độ, phần lớn sẽ bị chặn với mã 429:

python scripts/load_test.py --scenario login -n 60 -c 10

Tạo tải để biểu đồ Grafana có số liệu:

python scripts/load_test.py --scenario health -n 3000 -c 20

Trong đó n là tổng số yêu cầu, c là số yêu cầu gửi song song. Nhận nhiều mã 429 không phải là
lỗi, đó là lúc cơ chế giới hạn tốc độ đang làm việc.
"""
import argparse
import collections
import concurrent.futures
import json
import time
import urllib.error
import urllib.request

# Ba kịch bản, mỗi kịch bản gồm cách gửi, địa chỉ và dữ liệu. Với login ta gửi dữ liệu rỗng, nên yêu
# cầu lọt qua Nginx sẽ nhận 422, còn bị chặn thì nhận 429.
SCENARIOS = {
    "login": ("POST", "/api/auth/login", {}),
    "health": ("GET", "/api/files/health/live", None),
    "ready": ("GET", "/api/auth/health/ready", None),
}


# Gửi một yêu cầu và trả về mã kết quả.
def hit(method, url, body):
    data = json.dumps(body).encode() if body is not None else None
    headers = {"Content-Type": "application/json"} if data is not None else {}
    req = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.status
    except urllib.error.HTTPError as e:
        return e.code
    except Exception:
        return "LOI_KET_NOI"


# Đọc các tham số người dùng gõ vào.
def main():
    p = argparse.ArgumentParser()
    p.add_argument("--base", default="http://localhost:8088")
    p.add_argument("--scenario", choices=SCENARIOS, default="health")
    p.add_argument("-n", type=int, default=100, help="tổng số request")
    p.add_argument("-c", type=int, default=10, help="số request song song")
    args = p.parse_args()

    method, path, body = SCENARIOS[args.scenario]
    url = args.base.rstrip("/") + path
    # Bấm giờ, mở c luồng gửi song song cho đủ n yêu cầu rồi tính thời gian.
    t0 = time.perf_counter()
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.c) as pool:
        codes = list(pool.map(lambda _: hit(method, url, body), range(args.n)))
    elapsed = time.perf_counter() - t0

    # In tổng kết, mỗi mã kết quả nhận được bao nhiêu lần.
    print(f"{method} {url}  —  {args.n} request, {args.c} luong, {elapsed:.1f} giay ({args.n / elapsed:.0f} req/s)")
    for code, count in sorted(collections.Counter(codes).items(), key=lambda x: str(x[0])):
        print(f"  {code}: {count}")


if __name__ == "__main__":
    main()
