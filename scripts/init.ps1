<#
.SYNOPSIS
  Khoi tao toan bo ha tang Local Docs Platform bang MOT lenh.
.EXAMPLE
  .\scripts\init.ps1
#>
#Requires -Version 5.1
# KHONG dung "Stop": trong PowerShell 5.1, chuong trinh ngoai (docker) ghi ra stderr se bi coi la loi
# va lam dung script sai cho. Thay vao do, kiem tra $LASTEXITCODE sau MOI lenh docker.
$ErrorActionPreference = "Continue"
Set-Location (Split-Path -Parent $PSScriptRoot)          # luon chay o thu muc goc du an

$Total = 9
function Step($n, $msg) { Write-Host "`n[$n/$Total] $msg" -ForegroundColor Cyan }
function Ok($msg)       { Write-Host "  [OK] $msg" -ForegroundColor Green }
function Die($msg)      { Write-Host "  [LOI] $msg" -ForegroundColor Red; exit 1 }

function New-Secret([int]$Bytes = 24) {
    # Bo sinh so ngau nhien MAT MA (khong dung Get-Random)
    $buf = New-Object byte[] $Bytes
    $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    $rng.GetBytes($buf); $rng.Dispose()
    return -join ($buf | ForEach-Object { $_.ToString("x2") })
}

function Get-EnvValue([string]$Name, [string]$Default = "") {
    $line = Get-Content ".env" -Encoding UTF8 | Where-Object { $_ -match "^$Name=" } | Select-Object -First 1
    if ($line) { $v = ($line -split "=", 2)[1].Trim(); if ($v) { return $v } }
    return $Default
}

function Wait-Http([string]$Url, [int]$Tries = 30) {
    for ($i = 1; $i -le $Tries; $i++) {
        try {
            $r = Invoke-WebRequest -Uri $Url -UseBasicParsing -TimeoutSec 5
            if ($r.StatusCode -eq 200) { return $true }
        } catch { }
        Start-Sleep -Seconds 2
    }
    return $false
}

Write-Host "===============================================" -ForegroundColor Yellow
Write-Host "  LOCAL DOCS PLATFORM - Khoi tao tu dong"        -ForegroundColor Yellow
Write-Host "===============================================" -ForegroundColor Yellow

# ---------- 1. Docker ----------
Step 1 "Kiem tra Docker..."
if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    Die "Chua cai Docker Desktop. Tai tai https://www.docker.com/products/docker-desktop/"
}
docker info > $null 2>&1
if ($LASTEXITCODE -ne 0) { Die "Docker Desktop chua chay. Mo Docker Desktop, doi 'Engine running' roi chay lai." }
Ok (docker --version)

# ---------- 2. Compose v2+ ----------
Step 2 "Kiem tra Docker Compose..."
$ver = docker compose version --short 2>$null
if ($LASTEXITCODE -ne 0 -or -not $ver) { Die "Khong tim thay lenh 'docker compose' (Compose v2 tro len)." }
$major = [int](($ver -replace '^v', '').Split('.')[0])
if ($major -lt 2) { Die "Can Docker Compose v2 tro len, may dang co $ver" }
Ok "Docker Compose $ver"

# ---------- 3. .env + sinh bi mat ngau nhien ----------
Step 3 "Chuan bi cau hinh .env..."
if (-not (Test-Path ".env")) {
    if (-not (Test-Path ".env.example")) { Die "Thieu file .env.example" }
    $lines = Get-Content ".env.example" -Encoding UTF8 | ForEach-Object {
        if ($_ -match '^([A-Z0-9_]+)=__GENERATE__\s*$') { "$($Matches[1])=$(New-Secret)" } else { $_ }
    }
    # WriteAllLines ghi UTF-8 KHONG BOM (Set-Content cua PS 5.1 se ghi BOM)
    [System.IO.File]::WriteAllLines((Join-Path (Get-Location) ".env"), [string[]]$lines)
    Ok "Da tao .env, sinh ngau nhien mat khau va JWT_SECRET"
} else {
    # Chi bat dong "TEN_BIEN=__GENERATE__" - dong chu thich dau file cung chua chu __GENERATE__
    if (Select-String -Path ".env" -Pattern '^[A-Z0-9_]+=__GENERATE__' -Quiet) {
        Die ".env van con gia tri __GENERATE__. Xoa file .env roi chay lai de sinh moi."
    }
    Ok ".env da ton tai - giu nguyen"
}

# ---------- 4. Cong ----------
Step 4 "Kiem tra cong..."
$gw = Get-EnvValue "GATEWAY_PORT" "8088"
$ports = @([int]$gw, 9000, 9001, 8025)   # 8025 = hop thu Mailpit (Tuan 3 - Ngay 8)
if ((Get-EnvValue "COMPOSE_PROFILES") -match "monitoring") { $ports += 3000, 9090 }
$running = docker compose ps -q 2>$null
if ($running) {
    Ok "He thong dang chay - bo qua kiem tra cong"
} else {
    foreach ($p in $ports) {
        if (Get-NetTCPConnection -LocalPort $p -State Listen -ErrorAction SilentlyContinue) {
            Die "Cong $p dang bi chiem boi ung dung khac. Dong ung dung do (hoac doi GATEWAY_PORT trong .env) roi chay lai."
        }
    }
    Ok "Cac cong $($ports -join ', ') deu trong"
}

# ---------- 5. Build ----------
Step 5 "Build image cho 2 microservice..."
docker compose build auth-service file-service
if ($LASTEXITCODE -ne 0) { Die "Build image that bai - doc log phia tren" }
Ok "Da build auth-service, file-service"

# ---------- 6. Ha tang nen ----------
Step 6 "Khoi dong PostgreSQL va MinIO..."
docker compose up -d --wait postgres minio
if ($LASTEXITCODE -ne 0) { docker compose logs --tail=50 postgres minio; Die "PostgreSQL/MinIO khong khoi dong duoc" }
Ok "PostgreSQL va MinIO da healthy"

# ---------- 7. Bucket ----------
Step 7 "Khoi tao Object Storage..."
docker compose run --rm minio-init
if ($LASTEXITCODE -ne 0) { Die "Khong tao duoc bucket MinIO" }
Ok "Bucket da san sang"

# ---------- 8. Migration ----------
Step 8 "Ap dung database migration..."
docker compose run --rm --no-deps auth-service alembic upgrade head
if ($LASTEXITCODE -ne 0) { Die "Migration auth-service that bai" }
docker compose run --rm --no-deps file-service alembic upgrade head
if ($LASTEXITCODE -ne 0) { Die "Migration file-service that bai" }
Ok "Schema auth va files da o phien ban moi nhat"

# ---------- 9. Toan bo + kiem chung ----------
Step 9 "Khoi dong toan bo he thong..."
docker compose up -d --wait
if ($LASTEXITCODE -ne 0) { docker compose ps -a; docker compose logs --tail=80; Die "He thong khong khoi dong duoc" }
$base = "http://localhost:$gw"
foreach ($u in @("$base/api/auth/health/ready", "$base/api/files/health/ready")) {
    if (-not (Wait-Http $u)) { Die "Kiem chung that bai: $u khong tra ve 200" }
}
Ok "auth-service va file-service da READY"

Write-Host "`n===============================================" -ForegroundColor Green
Write-Host "  HA TANG DA SAN SANG"                             -ForegroundColor Green
Write-Host "===============================================" -ForegroundColor Green
Write-Host "  Web             : $base"
Write-Host "  Trang trang thai: $base/status.html"
Write-Host "  Swagger auth    : $base/api/auth/docs"
Write-Host "  Swagger files   : $base/api/files/docs"
Write-Host "  MinIO Console   : http://localhost:9001"
Write-Host "  Hop thu Mailpit : http://localhost:8025"
if ((Get-EnvValue "COMPOSE_PROFILES") -match "monitoring") {
    Write-Host "  Grafana         : http://localhost:3000"
    Write-Host "  Prometheus      : http://localhost:9090"
}
Write-Host ""
Write-Host "  Xem log : docker compose logs -f"
Write-Host "  Tat     : .\scripts\teardown.ps1"
Write-Host "===============================================" -ForegroundColor Green
