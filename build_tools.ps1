# Dong goi 3 tool thanh exe (PyInstaller onedir) + nen zip vao D:\allCode\release\
#   powershell -ExecutionPolicy Bypass -File build_tools.ps1 [-Only Zalo,Email,SMS]
# Moi zip giai nen ra 1 thu muc, chay file .exe ben trong. Khong dong goi du lieu ca nhan
# (.env, accounts.json, zalo_profiles, license.json, mau tin nhan).
param(
    [string[]]$Only = @("Zalo", "Email", "SMS"),
    [string]$Python = "D:\Programs\Python\python.exe"
)
$ErrorActionPreference = "Stop"
$root = $PSScriptRoot
$release = Join-Path $root "release"
New-Item -ItemType Directory -Force $release | Out-Null

function Build($dir, $spec, $outName) {
    Write-Host "== PyInstaller $spec"
    Push-Location (Join-Path $root $dir)
    try {
        # Qua cmd de gop stderr: PowerShell 5.1 coi stderr cua exe la loi khi ErrorActionPreference=Stop
        cmd /c "`"$Python`" -m PyInstaller $spec --noconfirm --clean --log-level WARN 2>&1" | Out-Host
        if ($LASTEXITCODE -ne 0) { throw "PyInstaller loi: $spec" }
    } finally { Pop-Location }
    return (Join-Path $root "$dir\dist\$outName")
}

function Zip($folder, $name) {
    $zip = Join-Path $release "$name.zip"
    if (Test-Path $zip) { Remove-Item $zip -Force }
    # tar.exe co san trong Windows 10/11, nen nhanh va on dinh hon Compress-Archive voi file lon
    tar.exe -a -c -f $zip -C (Split-Path $folder) (Split-Path $folder -Leaf)
    if ($LASTEXITCODE -ne 0) { throw "Nen zip loi: $name" }
    "{0}  ({1:N0} MB)" -f $zip, ((Get-Item $zip).Length / 1MB)
}

if ($Only -contains "Zalo") {
    $out = Build "ClaudeSpamZalo" "ZaloTool.spec" "ZaloTool"
    Zip $out "ZaloTool"
}

if ($Only -contains "Email") {
    $out = Build "SendingEmail" "EmailTool.spec" "EmailTool"
    Zip $out "EmailTool"
}

if ($Only -contains "SMS") {
    # Gui SMS qua app SMS Gateway tren dien thoai -> khong dong goi KDE Connect nua.
    # Tat chuong trinh dang chay tu ban build cu (vd KDE Connect cu) de PyInstaller xoa duoc dist\SMSTool
    $smsDir = Join-Path $root "sms_excel_kdeconnect"
    Get-Process | Where-Object { $_.Path -like "$smsDir\dist\*" } | Stop-Process -Force
    Start-Sleep 2
    $out = Build "sms_excel_kdeconnect" "spamSMS.spec" "SMSTool"
    Zip $out "SMSTool"
}
