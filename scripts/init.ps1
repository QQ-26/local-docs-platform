#Requires -Version 5.1
# File này là gì: script cài đặt và bật toàn bộ hệ thống chỉ bằng một lệnh. Mở PowerShell tại thư mục
# dự án rồi gõ .\scripts\init.ps1
#
# Script làm 9 bước theo thứ tự. Bước nào hỏng thì dừng ngay và in cách sửa. Chạy lại bao nhiêu lần
# cũng được, dữ liệu đang có không bị mất.
#
# Cách đọc: chữ có dấu $ đứng trước là biến, tức là ô nhớ có tên. Khối bắt đầu bằng function là một
# việc nhỏ được đặt tên để gọi lại nhiều lần.

# Không cho PowerShell tự dừng khi Docker in chữ ra luồng lỗi, vì Docker in cả thông báo bình thường ở
# đó. Thay vào đó, sau mỗi lệnh ta tự xem $LASTEXITCODE. Số 0 là thành công, số khác 0 là lỗi.
$ErrorActionPreference = "Continue"
# Luôn chuyển về thư mục gốc của dự án, dù người dùng đang đứng ở đâu.
Set-Location (Split-Path -Parent $PSScriptRoot)

# Ba hàm in thông báo. Step in tên bước, Ok in dòng thành công màu xanh, Die in lỗi màu đỏ rồi dừng
# script.
$Total = 9
function Step($n, $msg) { Write-Host "`n[$n/$Total] $msg" -ForegroundColor Cyan }
function Ok($msg)       { Write-Host "  [OK] $msg" -ForegroundColor Green }
function Die($msg)      { Write-Host "  [LOI] $msg" -ForegroundColor Red; exit 1 }

# Sinh mật khẩu ngẫu nhiên dài 48 ký tự. Dùng bộ sinh số dành cho bảo mật, vì Get-Random thông thường
# có thể đoán được.
function New-Secret([int]$Bytes = 24) {
    $buf = New-Object byte[] $Bytes
    $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    $rng.GetBytes($buf); $rng.Dispose()
    return -join ($buf | ForEach-Object { $_.ToString("x2") })
}

# Đọc giá trị của một biến trong file .env. Không có thì trả về giá trị mặc định.
function Get-EnvValue([string]$Name, [string]$Default = "") {
    $line = Get-Content ".env" -Encoding UTF8 | Where-Object { $_ -match "^$Name=" } | Select-Object -First 1
    if ($line) { $v = ($line -split "=", 2)[1].Trim(); if ($v) { return $v } }
    return $Default
}

# Gọi thử một địa chỉ web nhiều lần, mỗi lần cách nhau 2 giây, tới khi nhận mã 200 nghĩa là đã sẵn
# sàng.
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

# ---- Bước 1: máy đã cài Docker và Docker đang chạy chưa ----
Step 1 "Kiem tra Docker..."
if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    Die "Chua cai Docker Desktop. Tai tai https://www.docker.com/products/docker-desktop/"
}
docker info > $null 2>&1
if ($LASTEXITCODE -ne 0) { Die "Docker Desktop chua chay. Mo Docker Desktop, doi 'Engine running' roi chay lai." }
Ok (docker --version)

# ---- Bước 2: Docker Compose có từ phiên bản 2 trở lên không ----
Step 2 "Kiem tra Docker Compose..."
$ver = docker compose version --short 2>$null
if ($LASTEXITCODE -ne 0 -or -not $ver) { Die "Khong tim thay lenh 'docker compose' (Compose v2 tro len)." }
# Lấy con số đầu tiên của phiên bản, ví dụ 5.7.0 thì lấy số 5.
$major = [int](($ver -replace '^v', '').Split('.')[0])
if ($major -lt 2) { Die "Can Docker Compose v2 tro len, may dang co $ver" }
Ok "Docker Compose $ver"

# ---- Bước 3: chuẩn bị file cấu hình .env ----
# Chưa có .env thì chép từ .env.example và thay mỗi __GENERATE__ bằng một mật khẩu ngẫu nhiên. Đã có
# rồi thì giữ nguyên, vì đổi mật khẩu sẽ không mở được dữ liệu cũ.
Step 3 "Chuan bi cau hinh .env..."
if (-not (Test-Path ".env")) {
    if (-not (Test-Path ".env.example")) { Die "Thieu file .env.example" }
    $lines = Get-Content ".env.example" -Encoding UTF8 | ForEach-Object {
        if ($_ -match '^([A-Z0-9_]+)=__GENERATE__\s*$') { "$($Matches[1])=$(New-Secret)" } else { $_ }
    }
    # Ghi tệp theo cách này để không bị chèn ký tự ẩn BOM ở đầu, thứ làm Docker đọc sai dòng đầu tiên.
    [System.IO.File]::WriteAllLines((Join-Path (Get-Location) ".env"), [string[]]$lines)
    Ok "Da tao .env, sinh ngau nhien mat khau va JWT_SECRET"
} else {
    # Còn sót chữ __GENERATE__ nghĩa là mật khẩu chưa được sinh, nên phải dừng lại.
    if (Select-String -Path ".env" -Pattern '^[A-Z0-9_]+=__GENERATE__' -Quiet) {
        Die ".env van con gia tri __GENERATE__. Xoa file .env roi chay lai de sinh moi."
    }
    Ok ".env da ton tai - giu nguyen"
}

# ---- Bước 4: các cổng cần dùng có đang bị phần mềm khác chiếm không ----
Step 4 "Kiem tra cong..."
$gw = Get-EnvValue "GATEWAY_PORT" "8088"
# Cổng web, hai cổng của MinIO và cổng hộp thư Mailpit.
$ports = @([int]$gw, 9000, 9001, 8025)
if ((Get-EnvValue "COMPOSE_PROFILES") -match "monitoring") { $ports += 3000, 9090 }
# Hệ thống đang chạy sẵn thì chính nó đang giữ cổng, không cần kiểm tra.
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

# ---- Bước 5: đóng gói hai dịch vụ tự viết thành image ----
Step 5 "Build image cho 2 microservice..."
docker compose build auth-service file-service
if ($LASTEXITCODE -ne 0) { Die "Build image that bai - doc log phia tren" }
Ok "Da build auth-service, file-service"

# ---- Bước 6: bật cơ sở dữ liệu và kho tệp trước, vì hai dịch vụ kia cần chúng ----
# Tham số --wait nghĩa là chờ tới khi container báo healthy mới đi tiếp.
Step 6 "Khoi dong PostgreSQL va MinIO..."
docker compose up -d --wait postgres minio
if ($LASTEXITCODE -ne 0) { docker compose logs --tail=50 postgres minio; Die "PostgreSQL/MinIO khong khoi dong duoc" }
Ok "PostgreSQL va MinIO da healthy"

# ---- Bước 7: tạo ngăn chứa documents trong kho tệp ----
Step 7 "Khoi tao Object Storage..."
docker compose run --rm minio-init
if ($LASTEXITCODE -ne 0) { Die "Khong tao duoc bucket MinIO" }
Ok "Bucket da san sang"

# ---- Bước 8: tạo bảng trong cơ sở dữ liệu ----
# Alembic đọc các tệp migration rồi tạo hoặc nâng cấp bảng tới bản mới nhất. Làm lần lượt cho hai dịch
# vụ.
Step 8 "Ap dung database migration..."
docker compose run --rm --no-deps auth-service alembic upgrade head
if ($LASTEXITCODE -ne 0) { Die "Migration auth-service that bai" }
docker compose run --rm --no-deps file-service alembic upgrade head
if ($LASTEXITCODE -ne 0) { Die "Migration file-service that bai" }
Ok "Schema auth va files da o phien ban moi nhat"

# ---- Bước 9: bật tất cả rồi tự kiểm tra ----
Step 9 "Khoi dong toan bo he thong..."
docker compose up -d --wait
if ($LASTEXITCODE -ne 0) { docker compose ps -a; docker compose logs --tail=80; Die "He thong khong khoi dong duoc" }
$base = "http://localhost:$gw"
# Gọi thử địa chỉ báo sẵn sàng của hai dịch vụ. Nhận được mã 200 thì mới coi là cài xong.
foreach ($u in @("$base/api/auth/health/ready", "$base/api/files/health/ready")) {
    if (-not (Wait-Http $u)) { Die "Kiem chung that bai: $u khong tra ve 200" }
}
Ok "auth-service va file-service da READY"

# In các địa chỉ cần dùng cho người vận hành.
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
