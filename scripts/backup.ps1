<#
.SYNOPSIS  Sao luu PostgreSQL (schema auth + files) va toan bo file trong MinIO vao backup\<thoi-gian>\
#>
$ErrorActionPreference = "Continue"
Set-Location (Split-Path -Parent $PSScriptRoot)
function Die($m) { Write-Host "[LOI] $m" -ForegroundColor Red; exit 1 }

$ts  = Get-Date -Format "yyyyMMdd_HHmmss"
$dir = Join-Path "backup" $ts
New-Item -ItemType Directory -Force -Path $dir | Out-Null

Write-Host "[1/2] Sao luu PostgreSQL..." -ForegroundColor Cyan
# pg_dump chay BEN TRONG container, ghi ra file; -Fc = dinh dang nen cua Postgres
docker compose exec -T postgres sh -c 'pg_dump -U $POSTGRES_USER -d $POSTGRES_DB -Fc -n auth -n files -f /tmp/db.dump'
if ($LASTEXITCODE -ne 0) { Die "pg_dump that bai" }
# Chep file ra may bang docker compose cp (KHONG pipe qua PowerShell - PS 5.1 lam hong du lieu nhi phan)
docker compose cp postgres:/tmp/db.dump "$dir/db.dump"
if ($LASTEXITCODE -ne 0) { Die "Khong chep duoc file dump ra may" }
docker compose exec -T postgres rm -f /tmp/db.dump

Write-Host "[2/2] Sao luu MinIO..." -ForegroundColor Cyan
# Thu muc .\backup tren may duoc gan vao /backup trong container minio-init
docker compose run --rm -e TS=$ts minio-init 'mc alias set local http://minio:9000 $MINIO_ROOT_USER $MINIO_ROOT_PASSWORD > /dev/null && mkdir -p /backup/$TS/minio && mc mirror --overwrite local/$MINIO_BUCKET /backup/$TS/minio'
if ($LASTEXITCODE -ne 0) { Die "Sao luu MinIO that bai" }

$size = "{0:N1}" -f ((Get-ChildItem $dir -Recurse -File | Measure-Object Length -Sum).Sum / 1KB)
Write-Host "[OK] Da sao luu vao $dir ($size KB)" -ForegroundColor Green
Write-Host "     Khoi phuc: .\scripts\restore.ps1 -Timestamp $ts"
