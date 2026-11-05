# Dong goi tool SMS kem KDE Connect thanh SMSTool.zip
#   powershell -ExecutionPolicy Bypass -File build_release.ps1 [-KdeRoot D:\Programs]
# KdeRoot = thu muc cai KDE Connect ban Windows (chua bin\kdeconnectd.exe, bin\kdeconnect-cli.exe).
param(
    [string]$KdeRoot = "D:\Programs",
    [string]$Python = "D:\Programs\Python\python.exe"
)
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

if (-not (Test-Path "$KdeRoot\bin\kdeconnectd.exe")) { throw "Khong thay KDE Connect tai $KdeRoot\bin" }

Write-Host "[1/3] PyInstaller..."
& $Python -m PyInstaller spamSMS.spec --noconfirm --clean
if ($LASTEXITCODE -ne 0) { throw "PyInstaller loi" }

$out = Join-Path $PSScriptRoot "dist\SMSTool"
$kde = Join-Path $out "kdeconnect"
Write-Host "[2/3] Chep KDE Connect -> $kde"
# Chi chep cac thu muc cua KDE Connect (KdeRoot co the chua ca app khac nhu Python, Git...)
foreach ($d in "bin", "lib", "share", "etc", "licenses") {
    if (Test-Path "$KdeRoot\$d") {
        robocopy "$KdeRoot\$d" "$kde\$d" /E /NFL /NDL /NJH /NJS /NP | Out-Null
        if ($LASTEXITCODE -ge 8) { throw "robocopy loi khi chep $d" }
    }
}
@"
KDE Connect (https://kdeconnect.kde.org) - phan mem ma nguon mo, giay phep GNU GPL v2+.
Ma nguon: https://invent.kde.org/network/kdeconnect-kde
Giay phep cac thanh phan: xem thu muc licenses\.
Thu muc nay duoc dong goi kem tool SMS va chay nhu mot chuong trinh rieng (kdeconnectd.exe, kdeconnect-cli.exe).
"@ | Set-Content -Encoding UTF8 "$kde\README-KDE-Connect.txt"

Write-Host "[3/3] Nen SMSTool.zip..."
$zip = Join-Path $PSScriptRoot "dist\SMSTool.zip"
if (Test-Path $zip) { Remove-Item $zip -Force }
Compress-Archive -Path $out -DestinationPath $zip -CompressionLevel Optimal
"{0}  ({1:N0} MB)" -f $zip, ((Get-Item $zip).Length / 1MB)
