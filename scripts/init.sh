#!/usr/bin/env bash
# Bản dành cho Linux, macOS và máy kiểm tra tự động của GitHub. Làm đúng 9 bước như init.ps1.
# Chạy bằng lệnh: bash scripts/init.sh
# Thêm --ci khi chạy trên GitHub để bỏ qua bước kiểm tra cổng.

# Có lỗi thì dừng ngay, dùng biến chưa khai báo cũng coi là lỗi. Dòng sau chuyển về thư mục gốc dự án.
set -euo pipefail
cd "$(dirname "$0")/.."

# Xem người dùng có gõ thêm --ci hay không.
CI_MODE=false
if [[ "${1:-}" == "--ci" ]]; then CI_MODE=true; fi
TOTAL=9
# Các hàm nhỏ: in tên bước, in thành công, in lỗi rồi dừng, đọc một biến trong .env, và chờ một địa
# chỉ web sẵn sàng. Các ký hiệu \033 dùng để đổi màu chữ.
step() { printf '\n\033[36m[%s/%s] %s\033[0m\n' "$1" "$TOTAL" "$2"; }
ok()   { printf '  \033[32m[OK]\033[0m %s\n' "$1"; }
die()  { printf '  \033[31m[LOI]\033[0m %s\n' "$1"; exit 1; }
env_value() { grep -E "^$1=" .env | head -n1 | cut -d= -f2- || true; }
wait_http() { for _ in $(seq 1 30); do curl -sf -o /dev/null "$1" && return 0; sleep 2; done; return 1; }

# ---- Bước 1: Docker đã cài và đang chạy chưa ----
step 1 "Kiem tra Docker..."
command -v docker >/dev/null || die "Chua cai Docker"
docker info >/dev/null 2>&1 || die "Docker daemon chua chay"
ok "$(docker --version)"

# ---- Bước 2: Docker Compose có từ phiên bản 2 trở lên không ----
step 2 "Kiem tra Docker Compose..."
ver=$(docker compose version --short 2>/dev/null) || die "Khong tim thay 'docker compose'"
major=${ver#v}; major=${major%%.*}
[[ "$major" -ge 2 ]] || die "Can Compose v2 tro len, dang co $ver"
ok "Docker Compose $ver"

# ---- Bước 3: tạo .env từ bản mẫu, thay __GENERATE__ bằng chuỗi ngẫu nhiên ----
step 3 "Chuan bi cau hinh .env..."
if [[ ! -f .env ]]; then
  [[ -f .env.example ]] || die "Thieu .env.example"
  while IFS= read -r line || [[ -n "$line" ]]; do
    if [[ "$line" =~ ^([A-Z0-9_]+)=__GENERATE__[[:space:]]*$ ]]; then
      echo "${BASH_REMATCH[1]}=$(openssl rand -hex 24)"
    else
      echo "$line"
    fi
  done < .env.example > .env
  ok "Da tao .env voi mat khau ngau nhien"
else
  if grep -qE '^[A-Z0-9_]+=__GENERATE__' .env; then die ".env con gia tri __GENERATE__ - xoa .env roi chay lai"; fi
  ok ".env da ton tai - giu nguyen"
fi

# ---- Bước 4: các cổng còn trống không ----
step 4 "Kiem tra cong..."
gw=$(env_value GATEWAY_PORT); gw=${gw:-8088}
if $CI_MODE; then
  ok "Che do CI - bo qua"
elif [[ -n "$(docker compose ps -q 2>/dev/null)" ]]; then
  ok "He thong dang chay - bo qua"
else
  # Cổng web, hai cổng của MinIO, cổng hộp thư Mailpit. Bật giám sát thì thêm Grafana và Prometheus.
  ports=("$gw" 9000 9001 8025)
  if [[ "$(env_value COMPOSE_PROFILES)" == *monitoring* ]]; then ports+=(3000 9090); fi
  for p in "${ports[@]}"; do
    if command -v ss >/dev/null && ss -ltn | grep -q ":$p "; then die "Cong $p dang bi chiem"; fi
  done
  ok "Cac cong ${ports[*]} deu trong"
fi

# ---- Bước 5: đóng gói hai dịch vụ thành image. Dấu || nghĩa là nếu lệnh trước lỗi thì chạy lệnh sau
# ----
step 5 "Build image..."
docker compose build auth-service file-service || die "Build that bai"
ok "Da build"

# ---- Bước 6: bật cơ sở dữ liệu và kho tệp ----
step 6 "Khoi dong PostgreSQL va MinIO..."
docker compose up -d --wait postgres minio || { docker compose logs --tail=50 postgres minio; die "Ha tang nen loi"; }
ok "PostgreSQL va MinIO da healthy"

# ---- Bước 7: tạo ngăn chứa trong kho tệp ----
step 7 "Tao bucket..."
docker compose run --rm minio-init || die "Khong tao duoc bucket"
ok "Bucket san sang"

# ---- Bước 8: tạo hoặc nâng cấp các bảng ----
step 8 "Migration..."
docker compose run --rm --no-deps auth-service alembic upgrade head || die "Migration auth-service that bai"
docker compose run --rm --no-deps file-service alembic upgrade head || die "Migration file-service that bai"
ok "Migration xong"

# ---- Bước 9: bật tất cả rồi gọi thử để chắc hệ thống đã sẵn sàng ----
step 9 "Khoi dong toan bo..."
docker compose up -d --wait || { docker compose ps -a; docker compose logs --tail=80; die "He thong loi"; }
for u in "http://localhost:$gw/api/auth/health/ready" "http://localhost:$gw/api/files/health/ready"; do
  wait_http "$u" || die "Kiem chung that bai: $u"
done
ok "Tat ca service READY - http://localhost:$gw"
