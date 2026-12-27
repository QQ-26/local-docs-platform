# Local Docs Platform

![CI](https://github.com/QQ-26/local-docs-platform/actions/workflows/ci.yml/badge.svg)

Hạ tầng **microservices chạy cục bộ**, dựng và vận hành tự động bằng **Docker Compose**: áp dụng cho một hệ thống quản lý tài liệu.
Có 2 microservice FastAPI (định danh, tài liệu), dùng Nginx làm API Gateway, PostgreSQL làm CSDL và MinIO làm kho file (tương thích S3). Toàn bộ hệ thống cài đặt bằng **một lệnh**, có sao lưu/phục hồi và tự phục hồi khi container chết hoặc treo.

**Chức năng người dùng:** đăng ký (có xác nhận email), đăng nhập (JWT), quên mật khẩu bằng link đặt lại · upload / tải xuống (presigned URL) tài liệu · **thùng rác** khôi phục được tài liệu đã xóa · **chia sẻ tài liệu hoặc cả thư mục qua đường dẫn** có hạn, dán đường dẫn để nhận, xem ai đã nhận và ngừng với từng người · **tìm theo tên** trong tất cả tài liệu (gõ không dấu vẫn ra), **lọc theo loại**, **sắp xếp theo thời gian**, xem dạng **danh sách hoặc lưới** có hình xem trước · **chọn nhiều tài liệu** để tải xuống thành một tệp zip hoặc xóa · **tải cả thư mục** thành tệp zip giữ nguyên thư mục con · **thư mục** lồng nhau, chuyển tài liệu giữa các thư mục.

---

## 1. Kiến trúc

```
                         Trình duyệt người dùng
                                  │
                 http://localhost:8088          http://localhost:9000
                                  │                (tải file bằng presigned URL)
        ┌─────────────────────────▼────────────────────────┐    │
        │          NGINX — API GATEWAY   (≈ AWS ALB)       │    │
        │  /              → giao diện web tĩnh (frontend/) │    │
        │  /api/auth/*    → auth-service:8001              │    │
        │  /api/files/*   → file-service:8002              │    │
        │  Rate limit · Security headers · giới hạn upload │    │
        └──────────┬──────────────────────────┬────────────┘    │
                   │                          │                 │
     ┌─────────────▼───────────┐   ┌──────────▼──────────────┐  │
     │      AUTH-SERVICE       │   │      FILE-SERVICE       │  │
     │      FastAPI :8001      │   │      FastAPI :8002      │  │
     │  đăng ký · đăng nhập    │   │  upload · tải · xóa     │  │
     │  ký JWT · email (SMTP)  │   │  chia sẻ · tìm · thư mục│  │
     │                         │   │  tự kiểm tra JWT,       │  │
     │                         │   │  KHÔNG gọi auth-service │  │
     └─────────────┬───────────┘   └─────┬─────────────┬─────┘  │
                   ▼                     ▼             ▼        ▼
     ┌──────────────────────────────────────┐   ┌───────────────────┐
     │       POSTGRESQL 16  (≈ AWS RDS)     │   │   MINIO (≈ S3)    │
     │  schema auth  ← chỉ auth_user vào    │   │  bucket documents │
     │  schema files ← chỉ files_user vào   │   │  (riêng tư)       │
     └──────────────────────────────────────┘   └───────────────────┘

  Lớp vận hành: autoheal (restart container TREO) · minio-init (tạo bucket, backup/restore file)
                mailpit (SMTP giả + hộp thư web)
  Giám sát (profile "monitoring", bật sẵn): Prometheus (kéo /metrics) · cAdvisor (CPU/RAM container) · Grafana
```

### Tương đương trên AWS

| Thành phần local | Tương đương AWS | Chức năng |
|---|---|---|
| Docker Container | ECS Task / EC2 | Đơn vị tính toán |
| `docker-compose.yml` | CloudFormation / ECS Task Definition | Infrastructure as Code |
| `init.ps1` / `init.sh` | AWS CDK / Terraform apply | Provisioning tự động |
| Nginx | Application Load Balancer | Định tuyến tầng 7, rate limit |
| auth-service / file-service | ECS Service | Microservice |
| PostgreSQL container | RDS for PostgreSQL | CSDL quan hệ |
| MinIO + Presigned URL | S3 + S3 Presigned URL | Object Storage, truy cập tạm thời có thời hạn |
| Mailpit | Amazon SES (sandbox) | Gửi email giao dịch |
| Docker Volume | EBS / EFS | Lưu trữ bền vững |
| Docker Network (bridge) | VPC + Security Group | Mạng riêng, cách ly |
| `.env` | Secrets Manager / SSM Parameter Store | Quản lý bí mật |
| HEALTHCHECK + autoheal | ECS Health Check + Auto Recovery | Tự phục hồi |
| `backup.ps1` / `restore.ps1` | AWS Backup / RDS Snapshot | Sao lưu & phục hồi |

---

## 2. Cài đặt bằng một lệnh

**Yêu cầu:** Windows 10/11 + [Docker Desktop](https://www.docker.com/products/docker-desktop/) (Compose v2 trở lên), cấp cho Docker ít nhất **4 GB RAM**. Các cổng 8088, 9000, 9001, 8025, 3000, 9090 phải còn trống. Python 3.10+ chỉ cần khi chạy test.

```powershell
git clone https://github.com/QQ-26/local-docs-platform.git
cd local-docs-platform
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned   # chỉ cần làm 1 lần: cho phép chạy script .ps1
.\scripts\init.ps1
```

Linux / macOS: `bash scripts/init.sh`

Script chạy **9 bước**: kiểm tra Docker → kiểm tra Compose → sinh `.env` (mật khẩu và khóa JWT **ngẫu nhiên**) → kiểm tra cổng → build image → khởi động PostgreSQL + MinIO → tạo bucket → chạy migration → khởi động toàn bộ và gọi thử `/health/ready`. Bước nào lỗi thì script dừng ngay và in hướng dẫn sửa. Có thể chạy lại bao nhiêu lần cũng được (idempotent).

### Địa chỉ sau khi cài

| Thành phần | Địa chỉ |
|---|---|
| Giao diện web | http://localhost:8088 |
| Trang trạng thái hệ thống | http://localhost:8088/status.html |
| Swagger auth-service | http://localhost:8088/api/auth/docs |
| Swagger file-service | http://localhost:8088/api/files/docs |
| MinIO Console | http://localhost:9001 (tài khoản: `MINIO_ROOT_USER` / `MINIO_ROOT_PASSWORD` trong `.env`) |
| Hộp thư Mailpit (email xác nhận, đặt lại mật khẩu) | http://localhost:8025 |
| Grafana: dashboard **Doc Platform - Tổng quan** | http://localhost:3000 (`admin` / `GRAFANA_ADMIN_PASSWORD` trong `.env`) |
| Prometheus | http://localhost:9090/targets |

**Giám sát** được bật sẵn. Máy yếu muốn tắt thì để trống `COMPOSE_PROFILES=` trong `.env` rồi chạy `docker compose --profile monitoring stop prometheus grafana cadvisor`. Dashboard Grafana được nạp tự động từ `infra/grafana/provisioning/`, không cần tạo tay.

> Đăng ký tài khoản xong, mở **Mailpit** và bấm link trong thư "Xác nhận email". Chưa xác nhận thì chưa đăng nhập được.

---

## 3. API

Nginx **cắt tiền tố** trước khi chuyển tiếp: trình duyệt gọi `/api/auth/login` thì auth-service nhận `/login`. API nghiệp vụ của file-service đều cần header `Authorization: Bearer <jwt>`.

### auth-service: `http://localhost:8088/api/auth/...`

| Method | Đường dẫn | Mô tả |
|---|---|---|
| POST | `/register` | Đăng ký `{username, email, password}` → `201` + gửi email xác nhận |
| POST | `/login` | `{username, password}` → JWT · `403` nếu email chưa xác nhận |
| GET | `/me` | Thông tin người dùng hiện tại |
| POST | `/verify-email` | `{token}` từ link trong email |
| POST | `/resend-verification` | `{email}`: luôn trả cùng một câu (chống dò email) |
| POST | `/forgot-password` | `{email}`: luôn trả cùng một câu |
| POST | `/reset-password` | `{token, new_password}` |
| GET | `/health/live` · `/health/ready` | Liveness / Readiness |

### file-service: `http://localhost:8088/api/files/...`

| Method | Đường dẫn | Mô tả |
|---|---|---|
| POST | `/upload` | multipart `file` (+ `folder_id` tùy chọn), tối đa 50 MB |
| GET | `/?page=&size=&q=&type=&folder=` | Danh sách tài liệu của mình. `q`: tìm theo tên (không dấu được) · `type`: `pdf` `word` `excel` `powerpoint` `image` `other` · `folder`: `root` hoặc id (bỏ trống = toàn bộ kho) |
| GET | `/browse?view=&q=&type=&folder=&sort=&page=&size=` | Danh sách của trang chính. `view`: `home` (gộp của mình và được chia sẻ) `mine` `shared` `trash` · `sort`: `newest` `oldest` · `share`: mở một thư mục được chia sẻ · kèm số đếm theo loại |
| GET | `/stats` | Số tài liệu theo từng nhóm |
| GET | `/storage` | Dung lượng đã dùng và hạn mức của mình (mặc định 5 GB, đổi bằng `STORAGE_QUOTA_MB`), tính cả thùng rác |
| GET | `/{id}/download` | Presigned URL (hết hạn sau 15 phút) |
| PATCH | `/{id}` | Chuyển tài liệu `{folder_id}` (`null` = về gốc) |
| DELETE | `/{id}` | Chuyển tài liệu vào thùng rác |
| GET · DELETE | `/trash/` | Xem · dọn sạch thùng rác |
| GET | `/trash/{id}/download` | Presigned URL để xem trước tài liệu trong thùng rác |
| POST | `/trash/{id}/restore` | Khôi phục tài liệu |
| DELETE | `/trash/{id}` | Xóa vĩnh viễn |
| POST · DELETE | `/{id}/share` | Tạo đường dẫn chia sẻ `{expires_days: 1–30}` · ngừng chia sẻ với mọi người |
| POST | `/shared/open` | Người nhận mở đường dẫn `{token}` |
| GET | `/shared/` | Mục "Được chia sẻ với tôi" |
| GET · DELETE | `/shared/{share_id}/download` · `/shared/{share_id}` | Tải tài liệu được chia sẻ · gỡ khỏi danh sách |
| POST · DELETE | `/folders/{id}/share` | Tạo đường dẫn chia sẻ cả thư mục · ngừng chia sẻ |
| GET | `/folders/{id}/contents` `/shared/{share_id}/folders/{id}/contents` | Mọi tài liệu và thư mục con bên trong, để tải cả thư mục |
| GET | `/{id}/recipients` `/folders/{id}/recipients` | Những người đã mở đường dẫn, kể cả người đã bị ngừng |
| DELETE · POST | `…/recipients/{user_id}` `…/recipients/{user_id}/restore` | Ngừng chia sẻ với một người · cho phép lại |
| GET | `/shared/{share_id}/files/{id}/download` | Tải một tài liệu trong thư mục được chia sẻ |
| GET · POST | `/folders/` | Danh sách thư mục · tạo `{name, parent_id}` (tối đa 5 cấp) |
| PATCH · DELETE | `/folders/{id}` | Đổi tên · xóa thư mục **trống** |
| GET | `/health/live` · `/health/ready` | Liveness / Readiness (ready kiểm tra cả DB và MinIO) |

Mọi truy cập vào tài nguyên của người khác đều trả `404` (chống IDOR).

---

## 4. Vận hành

| Việc | Lệnh |
|---|---|
| Tắt hệ thống (giữ dữ liệu) | `.\scripts\teardown.ps1` |
| Tắt và **xóa sạch** dữ liệu | `.\scripts\teardown.ps1 -RemoveData` |
| Sao lưu CSDL + file | `.\scripts\backup.ps1` → `backup\<thời-gian>\` |
| Khôi phục | `.\scripts\restore.ps1 -Timestamp <thời-gian>` |
| Xem trạng thái / log | `docker compose ps` · `docker compose logs -f <service>` |
| Xem tài nguyên | `docker stats --no-stream` |
| Scale file-service | `docker compose up -d --scale file-service=3` (Nginx tự chia tải) |

**Tự phục hồi**
- Container **chết** (thử bằng `GET /api/files/debug/crash`): `restart: unless-stopped` khởi động lại trong khoảng 5 giây.
- Container **treo** (thử bằng `GET /api/files/debug/hang`): HEALTHCHECK báo `unhealthy`, sau đó **autoheal** restart container. Bản thân Docker không tự restart container `unhealthy`.
- Mọi container đều có giới hạn CPU/RAM và log xoay vòng (3 file × 10 MB).

> Endpoint `/debug/*` chỉ bật khi `ENABLE_DEBUG_ENDPOINTS=true`, dùng cho demo. Môi trường thật **phải** để `false`.

---

## 5. Kiểm thử

```powershell
# Test tự động: cần một Postgres test riêng ở cổng 5433
docker run -d --name pg-test -e POSTGRES_PASSWORD=testpw -e POSTGRES_DB=testdb -p 5433:5432 postgres:16-alpine
cd services\auth-service; pip install -r requirements.txt -r requirements-dev.txt; pytest --cov=app; cd ..\..
cd services\file-service; pip install -r requirements.txt -r requirements-dev.txt; pytest --cov=app; cd ..\..

# Smoke test end-to-end trên hệ thống đang chạy (chỉ dùng thư viện chuẩn Python)
python scripts\smoke_test.py --base http://localhost:8088 --mailpit http://localhost:8025

# Bắn tải: xem rate limit trả 429
python scripts\load_test.py --scenario login -n 60 -c 10

# Lint + định dạng (cấu hình trong ruff.toml)
ruff check services ; ruff format --check services
```

### CI (GitHub Actions)

Mỗi lần push lên `main`, `.github/workflows/ci.yml` chạy 5 job:

| Job | Việc |
|---|---|
| `lint` | `ruff check` + `ruff format --check` |
| `test` | pytest + coverage cho từng service, với Postgres thật (service container) |
| `build` | build image 2 service bằng Buildx, có cache |
| `integration` | chạy **chính** `scripts/init.sh --ci` mà người dùng chạy, rồi `smoke_test.py` end-to-end |
| `security` | Trivy quét lỗ hổng `CRITICAL`/`HIGH` của 2 image (chỉ báo cáo, chưa chặn pipeline) |

---

## 6. Cấu trúc thư mục

```
local-docs-platform/
├─ .github/workflows/ci.yml    # CI: lint · test · build · integration · Trivy
├─ docker-compose.yml          # toàn bộ hạ tầng (IaC)
├─ ruff.toml                   # cấu hình lint/format
├─ .env.example                # mẫu cấu hình — init sinh .env với bí mật ngẫu nhiên
├─ frontend/                   # giao diện web tĩnh (Nginx phục vụ)
│  ├─ index.html · dashboard.html · share.html · status.html
│  ├─ verify-email.html · forgot-password.html · reset-password.html
│  └─ css/ · fonts/ · js/      # js/vendor chứa pdf.js để xem trước tệp PDF
├─ infra/
│  ├─ nginx/                   # nginx.conf, proxy_common.conf
│  ├─ postgres/init/           # tạo role + schema riêng cho từng service
│  ├─ prometheus/              # prometheus.yml (tự phát hiện bản sao khi scale)
│  └─ grafana/provisioning/    # datasource + dashboard nạp tự động
├─ scripts/                    # init · teardown · backup · restore · smoke_test · load_test
└─ services/
   ├─ auth-service/            # FastAPI: app/, alembic/, tests/, Dockerfile
   └─ file-service/            # FastAPI: app/, alembic/, tests/, Dockerfile
```

## 7. Bảo mật đã áp dụng

- Không mở cổng PostgreSQL ra máy host. Bucket MinIO để riêng tư, chỉ tải được qua presigned URL có hạn.
- Mỗi service có DB role và schema riêng: `files_user` bị CSDL từ chối khi đọc `auth.users`.
- Mật khẩu băm bằng bcrypt. Token email và token chia sẻ chỉ lưu **SHA-256**, có hạn dùng.
- Ứng dụng chạy bằng user không phải root (image multi-stage). File cấu hình được mount chỉ đọc (`:ro`).
- Nginx giấu phiên bản, gắn security header, rate limit (trả `429`) và giới hạn upload 50 MB.
- Image được ghim phiên bản. `.env` không bao giờ được commit.
