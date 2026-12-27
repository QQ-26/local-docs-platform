# Script sao lưu, gõ .\scripts\backup.ps1
# Kết quả nằm trong thư mục backup, mỗi lần một thư mục con mang tên theo ngày giờ, gồm hai phần:
# db.dump là cơ sở dữ liệu, minio là các tệp đã tải lên. Hai phần được lưu cùng lúc để khớp nhau.

$ErrorActionPreference = "Continue"
Set-Location (Split-Path -Parent $PSScriptRoot)
# Hàm in lỗi rồi dừng.
function Die($m) { Write-Host "[LOI] $m" -ForegroundColor Red; exit 1 }

# Lấy ngày giờ hiện tại làm tên thư mục, ví dụ 20261226_105426.
$ts  = Get-Date -Format "yyyyMMdd_HHmmss"
$dir = Join-Path "backup" $ts
New-Item -ItemType Directory -Force -Path $dir | Out-Null

# ---- Phần 1: cơ sở dữ liệu ----
Write-Host "[1/2] Sao luu PostgreSQL..." -ForegroundColor Cyan
# Chạy pg_dump ngay trong container để xuất hai ngăn auth và files ra một tệp nén.
docker compose exec -T postgres sh -c 'pg_dump -U $POSTGRES_USER -d $POSTGRES_DB -Fc -n auth -n files -f /tmp/db.dump'
if ($LASTEXITCODE -ne 0) { Die "pg_dump that bai" }
# Chép tệp đó ra máy. Không dùng cách chuyển qua dấu | của PowerShell 5.1 vì sẽ làm hỏng tệp nén.
docker compose cp postgres:/tmp/db.dump "$dir/db.dump"
if ($LASTEXITCODE -ne 0) { Die "Khong chep duoc file dump ra may" }
# Xóa tệp tạm trong container.
docker compose exec -T postgres rm -f /tmp/db.dump

# ---- Phần 2: các tệp trong kho MinIO ----
Write-Host "[2/2] Sao luu MinIO..." -ForegroundColor Cyan
# Mượn container minio-init, dùng lệnh mc mirror để chép toàn bộ ngăn chứa ra thư mục backup.
docker compose run --rm -e TS=$ts minio-init 'mc alias set local http://minio:9000 $MINIO_ROOT_USER $MINIO_ROOT_PASSWORD > /dev/null && mkdir -p /backup/$TS/minio && mc mirror --overwrite local/$MINIO_BUCKET /backup/$TS/minio'
if ($LASTEXITCODE -ne 0) { Die "Sao luu MinIO that bai" }

# Cộng dung lượng các tệp vừa sao lưu để in ra màn hình.
$size = "{0:N1}" -f ((Get-ChildItem $dir -Recurse -File | Measure-Object Length -Sum).Sum / 1KB)
Write-Host "[OK] Da sao luu vao $dir ($size KB)" -ForegroundColor Green
Write-Host "     Khoi phuc: .\scripts\restore.ps1 -Timestamp $ts"
