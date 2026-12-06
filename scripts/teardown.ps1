<#
.SYNOPSIS  Tat he thong. Mac dinh GIU du lieu; -RemoveData de xoa sach (CSDL + file).
.EXAMPLE   .\scripts\teardown.ps1
.EXAMPLE   .\scripts\teardown.ps1 -RemoveData -Force
#>
param([switch]$RemoveData, [switch]$Force)
Set-Location (Split-Path -Parent $PSScriptRoot)

# Kem ca 2 profile de tat ca container giam sat va container tools (neu co)
$dcArgs = @("compose", "--profile", "monitoring", "--profile", "tools", "down", "--remove-orphans")
if ($RemoveData) {
    if (-not $Force) {
        $ans = Read-Host "Xoa TOAN BO du lieu (CSDL + file da upload)? Go 'yes' de xac nhan"
        if ($ans -ne "yes") { Write-Host "Da huy."; exit 0 }
    }
    $dcArgs += "-v"
}
& docker @dcArgs
if ($LASTEXITCODE -ne 0) { Write-Host "[LOI] docker compose down that bai" -ForegroundColor Red; exit 1 }
if ($RemoveData) { Write-Host "[OK] Da tat he thong va XOA du lieu" -ForegroundColor Yellow }
else             { Write-Host "[OK] Da tat he thong - du lieu van duoc giu" -ForegroundColor Green }
