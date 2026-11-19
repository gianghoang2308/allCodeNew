# Build TAT CA trong 1 lenh:
#   1. Chay test 5 tool (Zalo, Email PC, SMS PC, SMS Android, Email Android) - test hong thi DUNG, khong build
#   2. Build 3 zip PC (build_tools.ps1) + 2 APK  -> Install\
#   3. Chep vao Main\PC (zip) + Main\DienThoai (apk), giai nen lai Main\PC\<tool> (GIU du lieu nguoi dung:
#      templates.json, File Excel, log... nam canh file .exe)
#   4. Dien thoai dang cam USB (adb) -> cai lai 2 APK (giu du lieu trong app)
#   5. git commit + push len origin (allCodeNew)
#
#   powershell -ExecutionPolicy Bypass -File build_all.ps1 [-Message "noi dung commit"] [-SkipTests] [-NoInstall] [-NoPush]
param(
    [string]$Message = "",
    [switch]$SkipTests,
    [switch]$NoInstall,
    [switch]$NoPush,
    [string]$Python = "D:\Programs\Python\python.exe",
    [string]$JavaHome = "D:\Programs\jdk-17.0.21+9",
    [string]$Adb = "D:\Programs\android-sdk\platform-tools\adb.exe"
)
$ErrorActionPreference = "Stop"
$root = $PSScriptRoot
$install = Join-Path $root "Install"
$mainPc = Join-Path $root "Main\PC"
$mainPhone = Join-Path $root "Main\DienThoai"
$env:JAVA_HOME = $JavaHome
$started = Get-Date

function Step($text) { Write-Host ""; Write-Host "==== $text" -ForegroundColor Cyan }

# Chay lenh ngoai qua cmd (PowerShell 5.1 coi stderr cua exe la loi), dung han neu ma thoat khac 0
function Run($dir, $cmdline, $what) {
    # cd ngay trong cmd: Push-Location cua PowerShell khong doi thu muc that cua tien trinh con
    $path = Join-Path $root $dir
    cmd /c "cd /d `"$path`" && $cmdline 2>&1" | Out-Host
    if ($LASTEXITCODE -ne 0) { throw "$what LOI (ma $LASTEXITCODE) - da dung, khong build/commit." }
}

# ---------------------------------------------------------------- 1. Test
if (-not $SkipTests) {
    Step "1/5 Chay test"
    Run "ClaudeSpamZalo"   "`"$Python`" -m pytest -q -p no:cacheprovider" "Test Zalo"
    Run "SendingEmail"     "`"$Python`" -m pytest -q -p no:cacheprovider" "Test Email PC"
    Run "sms_gateway_tool" "`"$Python`" -m pytest -q -p no:cacheprovider" "Test SMS PC"
    Run "sms_android"      ".\gradlew.bat testDebugUnitTest -q" "Test SMS Android"
    Run "email_android"    ".\gradlew.bat testDebugUnitTest -q" "Test Email Android"
} else {
    Step "1/5 Bo qua test (-SkipTests)"
}

# ---------------------------------------------------------------- 2. Build
Step "2/5 Build 3 tool PC"
# Dong tool dang mo tu Main\PC (file .exe dang chay thi khong ghi de duoc)
Get-Process | Where-Object { $_.Path -and $_.Path -like "$mainPc\*" } | Stop-Process -Force -ErrorAction SilentlyContinue
& (Join-Path $root "build_tools.ps1") -Python $Python

Step "2/5 Build 2 APK"
Run "sms_android"   ".\gradlew.bat assembleRelease -q" "Build SMS APK"
Run "email_android" ".\gradlew.bat assembleRelease -q" "Build Email APK"
$apks = @{
    "SMSTool.apk"   = Join-Path $root "sms_android\app\build\outputs\apk\release\app-release.apk"
    "EmailTool.apk" = Join-Path $root "email_android\app\build\outputs\apk\release\app-release.apk"
}
foreach ($name in $apks.Keys) { Copy-Item $apks[$name] (Join-Path $install $name) -Force }

# ---------------------------------------------------------------- 3. Main\
Step "3/5 Cap nhat Main\"
New-Item -ItemType Directory -Force $mainPc, $mainPhone | Out-Null
foreach ($name in $apks.Keys) { Copy-Item (Join-Path $install $name) (Join-Path $mainPhone $name) -Force }
foreach ($tool in "ZaloTool", "EmailTool", "SMSTool") {
    $zip = Join-Path $install "$tool.zip"
    Copy-Item $zip (Join-Path $mainPc "$tool.zip") -Force
    # Zip chi co <tool>\<file>.exe + <tool>\_internal. Chi xoa 2 thu tu do roi giai nen lai,
    # file nguoi dung tao canh .exe (templates.json, File Excel, ui_settings.json, log) duoc giu nguyen.
    $dest = Join-Path $mainPc $tool
    $app = Join-Path $dest $tool
    if (Test-Path $app) {
        Get-ChildItem $app -Filter *.exe | Remove-Item -Force
        if (Test-Path "$app\_internal") { Remove-Item "$app\_internal" -Recurse -Force }
    }
    New-Item -ItemType Directory -Force $dest | Out-Null
    tar.exe -x -f $zip -C $dest
    if ($LASTEXITCODE -ne 0) { throw "Giai nen loi: $zip" }
    Write-Host "  $app"
}

# ---------------------------------------------------------------- 4. Cai APK
if ($NoInstall) {
    Step "4/5 Bo qua cai APK (-NoInstall)"
} elseif (-not (Test-Path $Adb)) {
    Step "4/5 Khong thay adb ($Adb) - bo qua cai APK"
} else {
    Step "4/5 Cai APK len dien thoai"
    $devices = @(cmd /c "`"$Adb`" devices 2>&1" | Select-String "\tdevice$")
    if ($devices.Count -eq 0) {
        Write-Host "  Khong co dien thoai nao cam USB (hoac chua bat Go loi USB) - bo qua." -ForegroundColor Yellow
    } else {
        foreach ($d in $devices) {
            $serial = ($d.Line -split "\t")[0]
            foreach ($name in $apks.Keys) {
                Write-Host "  $serial <- $name"
                # install -r: cai de, giu nguyen du lieu trong app (danh sach, mau, key)
                cmd /c "`"$Adb`" -s $serial install -r `"$(Join-Path $install $name)`" 2>&1" | Out-Host
                if ($LASTEXITCODE -ne 0) { Write-Host "  Cai $name loi tren $serial" -ForegroundColor Yellow }
            }
        }
    }
}

# ---------------------------------------------------------------- 5. Git
Step "5/5 Commit + push"
Push-Location $root
try {
    git -C $root add -A
    # Chan file nhay cam lot vao git (mat khau, key, du lieu khach)
    $staged = @(git -C $root diff --cached --name-only)
    $bad = $staged | Where-Object { $_ -match '(^|/)(\.env|license\.json|accounts\.json|smtp\.json|gateway\.json|session\.json)$|\.(sqlite3|db|xlsx|apk|zip|exe|jks|keystore)$' }
    if ($bad) {
        git -C $root reset -q
        throw "Khong commit: co file nhay cam / file build trong danh sach:`n  $($bad -join "`n  ")`nThem vao .gitignore roi chay lai."
    }
    if ($staged.Count -eq 0) {
        Write-Host "  Khong co thay doi code - khong commit."
    } else {
        if (-not $Message) { $Message = "Build tu dong " + (Get-Date -Format "dd/MM/yyyy HH:mm") }
        $msgFile = Join-Path $env:TEMP "build_all_commit.txt"
        $body = "$Message`n`n" + (($staged | ForEach-Object { "- $_" }) -join "`n") + "`n`nCo-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`n"
        [IO.File]::WriteAllText($msgFile, $body, (New-Object Text.UTF8Encoding $false))
        git -C $root commit -q -F $msgFile
        if ($LASTEXITCODE -ne 0) { throw "git commit loi" }
        Write-Host "  Commit: $(git -C $root log -1 --format='%h %s')"
    }
    if ($NoPush) {
        Write-Host "  Bo qua push (-NoPush)."
    } else {
        $ahead = [int](cmd /c "cd /d `"$root`" && git rev-list --count origin/main..HEAD 2>nul")
        if ($ahead -gt 0) {
            cmd /c "cd /d `"$root`" && git push origin HEAD:main 2>&1" | Out-Host
            if ($LASTEXITCODE -ne 0) { throw "git push loi" }
        } else {
            Write-Host "  Khong co commit moi de push."
        }
    }
} finally { Pop-Location }

$mins = [math]::Round(((Get-Date) - $started).TotalMinutes, 1)
Write-Host ""
Write-Host "XONG trong $mins phut. File o: $install  va  $(Join-Path $root 'Main')" -ForegroundColor Green
