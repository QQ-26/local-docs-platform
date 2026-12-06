#!/usr/bin/env python3
"""Bắn tải đơn giản (chỉ dùng thư viện chuẩn).

  python scripts/load_test.py --scenario login  -n 60   -c 10   # demo rate limit → thấy 429
  python scripts/load_test.py --scenario health -n 3000 -c 20   # tạo tải cho Grafana
Lưu ý: Gateway giới hạn 20 request/giây nên phần lớn request sẽ nhận 429 — đó là rate limit đang hoạt động.
"""
import argparse
import collections
import concurrent.futures
import json
import time
import urllib.error
import urllib.request

SCENARIOS = {
    "login": ("POST", "/api/auth/login", {}),  # body rỗng → 422 nếu lọt qua, 429 nếu bị chặn
    "health": ("GET", "/api/files/health/live", None),
    "ready": ("GET", "/api/auth/health/ready", None),
}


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


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--base", default="http://localhost:8088")
    p.add_argument("--scenario", choices=SCENARIOS, default="health")
    p.add_argument("-n", type=int, default=100, help="tổng số request")
    p.add_argument("-c", type=int, default=10, help="số request song song")
    args = p.parse_args()

    method, path, body = SCENARIOS[args.scenario]
    url = args.base.rstrip("/") + path
    t0 = time.perf_counter()
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.c) as pool:
        codes = list(pool.map(lambda _: hit(method, url, body), range(args.n)))
    elapsed = time.perf_counter() - t0

    print(f"{method} {url}  —  {args.n} request, {args.c} luong, {elapsed:.1f} giay ({args.n / elapsed:.0f} req/s)")
    for code, count in sorted(collections.Counter(codes).items(), key=lambda x: str(x[0])):
        print(f"  {code}: {count}")


if __name__ == "__main__":
    main()
