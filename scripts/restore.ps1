<#
.SYNOPSIS  Khoi phuc tu mot ban sao luu. He thong phai dang chay (chay init.ps1 truoc neu can).
.EXAMPLE   .\scripts\restore.ps1 -Timestamp 20261125_201500
#>
param([Parameter(Mandatory = $true)][string]$Timestamp)
$ErrorActionPreference = "Continue"
Set-Location (Split-Path -Parent $PSScriptRoot)
function Die($m) { Write-Host "[LOI] $m" -ForegroundColor Red; exit 1 }

$dir = Join-Path "backup" $Timestamp
if (-not (Test-Path "$dir/db.dump")) { Die "Khong tim thay $dir/db.dump" }

Write-Host "[1/3] Khoi phuc PostgreSQL..." -ForegroundColor Cyan
docker compose cp "$dir/db.dump" postgres:/tmp/db.dump
if ($LASTEXITCODE -ne 0) { Die "Khong chep duoc file dump vao container" }
# --clean --if-exists: xoa doi tuong hien co roi tao lai tu ban sao luu
docker compose exec -T postgres sh -c 'pg_restore -U $POSTGRES_USER -d $POSTGRES_DB --clean --if-exists --exit-on-error /tmp/db.dump'
if ($LASTEXITCODE -ne 0) { Die "pg_restore that bai" }
docker compose exec -T postgres rm -f /tmp/db.dump

Write-Host "[2/3] Khoi phuc MinIO..." -ForegroundColor Cyan
if (Test-Path "$dir/minio") {
    docker compose run --rm -e TS=$Timestamp minio-init 'mc alias set local http://minio:9000 $MINIO_ROOT_USER $MINIO_ROOT_PASSWORD > /dev/null && mc mirror --overwrite /backup/$TS/minio local/$MINIO_BUCKET'
    if ($LASTEXITCODE -ne 0) { Die "Khoi phuc MinIO that bai" }
} else {
    Write-Host "  [!] Ban sao luu khong co file MinIO - bo qua" -ForegroundColor Yellow
}

Write-Host "[3/3] Khoi dong lai 2 service..." -ForegroundColor Cyan
docker compose restart auth-service file-service
Write-Host "[OK] Da khoi phuc tu $dir" -ForegroundColor Green
