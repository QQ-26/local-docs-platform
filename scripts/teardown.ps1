# Script tắt hệ thống.
# Tắt và giữ dữ liệu: .\scripts\teardown.ps1
# Tắt và xóa sạch dữ liệu: .\scripts\teardown.ps1 -RemoveData
# Thêm -Force thì không hỏi lại.

param([switch]$RemoveData, [switch]$Force)
Set-Location (Split-Path -Parent $PSScriptRoot)

# Ghép sẵn lệnh docker compose down. Kèm hai profile để tắt luôn các container giám sát và tiện ích
# nếu đang chạy.
$dcArgs = @("compose", "--profile", "monitoring", "--profile", "tools", "down", "--remove-orphans")
if ($RemoveData) {
    # Xóa dữ liệu là việc không quay lại được, nên bắt người dùng gõ đủ chữ yes.
    if (-not $Force) {
        $ans = Read-Host "Xoa TOAN BO du lieu (CSDL + file da upload)? Go 'yes' de xac nhan"
        if ($ans -ne "yes") { Write-Host "Da huy."; exit 0 }
    }
    # Tham số -v là xóa cả volume, tức là xóa cơ sở dữ liệu và các tệp đã tải lên.
    $dcArgs += "-v"
}
# Chạy lệnh đã ghép ở trên.
& docker @dcArgs
if ($LASTEXITCODE -ne 0) { Write-Host "[LOI] docker compose down that bai" -ForegroundColor Red; exit 1 }
if ($RemoveData) { Write-Host "[OK] Da tat he thong va XOA du lieu" -ForegroundColor Yellow }
else             { Write-Host "[OK] Da tat he thong - du lieu van duoc giu" -ForegroundColor Green }
