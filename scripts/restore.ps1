# Script khôi phục từ một bản sao lưu. Hệ thống phải đang chạy.
# Ví dụ: .\scripts\restore.ps1 -Timestamp 20261226_105426
# Dữ liệu hiện tại trong cơ sở dữ liệu sẽ bị thay bằng dữ liệu trong bản sao lưu.

# Bắt buộc phải nói khôi phục từ bản nào.
param([Parameter(Mandatory = $true)][string]$Timestamp)
$ErrorActionPreference = "Continue"
Set-Location (Split-Path -Parent $PSScriptRoot)
# Hàm in lỗi rồi dừng.
function Die($m) { Write-Host "[LOI] $m" -ForegroundColor Red; exit 1 }

# Kiểm tra bản sao lưu có tồn tại không.
$dir = Join-Path "backup" $Timestamp
if (-not (Test-Path "$dir/db.dump")) { Die "Khong tim thay $dir/db.dump" }

# ---- Phần 1: cơ sở dữ liệu ----
Write-Host "[1/3] Khoi phuc PostgreSQL..." -ForegroundColor Cyan
docker compose cp "$dir/db.dump" postgres:/tmp/db.dump
if ($LASTEXITCODE -ne 0) { Die "Khong chep duoc file dump vao container" }
# Xóa các bảng hiện có rồi tạo lại từ bản sao lưu. Gặp lỗi thì dừng ngay.
docker compose exec -T postgres sh -c 'pg_restore -U $POSTGRES_USER -d $POSTGRES_DB --clean --if-exists --exit-on-error /tmp/db.dump'
if ($LASTEXITCODE -ne 0) { Die "pg_restore that bai" }
docker compose exec -T postgres rm -f /tmp/db.dump

# ---- Phần 2: chép các tệp ngược trở lại kho MinIO ----
Write-Host "[2/3] Khoi phuc MinIO..." -ForegroundColor Cyan
if (Test-Path "$dir/minio") {
    docker compose run --rm -e TS=$Timestamp minio-init 'mc alias set local http://minio:9000 $MINIO_ROOT_USER $MINIO_ROOT_PASSWORD > /dev/null && mc mirror --overwrite /backup/$TS/minio local/$MINIO_BUCKET'
    if ($LASTEXITCODE -ne 0) { Die "Khoi phuc MinIO that bai" }
} else {
    Write-Host "  [!] Ban sao luu khong co file MinIO - bo qua" -ForegroundColor Yellow
}

# ---- Phần 3: khởi động lại hai dịch vụ để chúng nhận dữ liệu mới ----
Write-Host "[3/3] Khoi dong lai 2 service..." -ForegroundColor Cyan
docker compose restart auth-service file-service
Write-Host "[OK] Da khoi phuc tu $dir" -ForegroundColor Green
