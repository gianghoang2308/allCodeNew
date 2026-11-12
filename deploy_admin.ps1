# Deploy Admin: test -> tach thu muc Admin/ -> push len github gianghoang2308/Admin (nhanh main) -> hostless tu build.
# Dung:  ./deploy_admin.ps1                      (deploy that)
#        ./deploy_admin.ps1 -DryRun              (lam het tru buoc push)
#        ./deploy_admin.ps1 -Message "noi dung"  (message cho commit tren repo Admin)
#        ./deploy_admin.ps1 -SkipTests           (bo qua test - khong khuyen)
# Chi deploy code DA COMMIT (HEAD). Admin/ con thay doi chua commit -> dung lai.
# File chi dung ky tu ASCII: Windows PowerShell 5.1 doc file khong BOM theo ma ANSI.
param(
    [string]$Message = "",
    [switch]$DryRun,
    [switch]$SkipTests,
    [string]$HealthUrl = "https://admintools.hostless.app/api/health",
    [int]$HealthWaitSeconds = 300
)

$ErrorActionPreference = "Stop"
$Root = $PSScriptRoot
$Remote = "admin"
$Branch = "main"

function Step($text) { Write-Host "`n==> $text" -ForegroundColor Cyan }
function Fail($text) { Write-Host "`n[LOI] $text" -ForegroundColor Red; exit 1 }
function Invoke-Git {
    $out = & git.exe -C $Root @args
    if ($LASTEXITCODE -ne 0) { Fail "git $($args -join ' ') that bai (ma $LASTEXITCODE)" }
    return $out
}

# ---------- 1) Kiem tra trang thai git ----------
Step "Kiem tra thay doi chua commit trong Admin/"
$dirty = Invoke-Git status --porcelain -- Admin
if ($dirty) {
    $dirty | ForEach-Object { Write-Host "   $_" }
    Fail "Admin/ con thay doi chua commit. Commit truoc roi deploy (script chi deploy HEAD)."
}
$head = (Invoke-Git rev-parse --short HEAD)
Write-Host "   OK - HEAD = $head"

# ---------- 2) Test ----------
if ($SkipTests) {
    Step "BO QUA test (-SkipTests)"
} else {
    Step "Test backend (pytest)"
    $py = Join-Path $Root "Admin\backend\.venv\Scripts\python.exe"
    if (-not (Test-Path $py)) { Fail "Khong thay $py (can tao venv cho Admin/backend)." }
    Push-Location (Join-Path $Root "Admin\backend")
    try { & $py -m pytest -q; $rc = $LASTEXITCODE } finally { Pop-Location }
    if ($rc -ne 0) { Fail "Test backend FAIL -> khong deploy." }

    Step "Build thu frontend (npm run build)"
    Push-Location (Join-Path $Root "Admin\frontend")
    try {
        if (-not (Test-Path "node_modules")) { & npm ci; if ($LASTEXITCODE -ne 0) { Fail "npm ci that bai." } }
        & npm run build; $rc = $LASTEXITCODE
    } finally { Pop-Location }
    if ($rc -ne 0) { Fail "Build frontend FAIL -> khong deploy." }
}

# ---------- 3) Tao commit cho repo Admin ----------
Step "Lay ban moi nhat cua $Remote/$Branch"
Invoke-Git fetch $Remote | Out-Null

Step "Tach thu muc Admin/ tu HEAD"
$split = (Invoke-Git subtree split --prefix=Admin HEAD | Select-Object -Last 1).Trim()
$tree = (Invoke-Git rev-parse "$split^{tree}").Trim()
$remoteTree = (Invoke-Git rev-parse "$Remote/$Branch^{tree}").Trim()
if ($tree -eq $remoteTree) {
    Write-Host "`n[OK] GitHub $Remote/$Branch da giong het Admin/ o HEAD ($head). Khong co gi de deploy." -ForegroundColor Green
    exit 0
}
Write-Host "   Cac file thay doi so voi ban dang chay:"
Invoke-Git diff --stat "$Remote/$Branch" $tree | ForEach-Object { Write-Host "   $_" }

if (-not $Message) { $Message = "Admin: deploy tu allCodeNew $head" }
$commit = (Invoke-Git commit-tree $tree -p "$Remote/$Branch" -m $Message).Trim()
Write-Host "   Commit moi: $commit (cha = $Remote/$Branch)"

if ($DryRun) {
    Write-Host "`n[DRY RUN] Dung truoc khi push. Lenh se chay: git push $Remote ${commit}:$Branch" -ForegroundColor Yellow
    exit 0
}

# ---------- 4) Push ----------
Step "Push len $Remote/$Branch"
Invoke-Git push $Remote "${commit}:$Branch"
Invoke-Git branch -f admin-deploy $commit | Out-Null
Write-Host "   Da push. Nhanh local admin-deploy = $commit"

# ---------- 5) Kiem tra backend con song ----------
# Luu y: health OK chi cho biet service dang chay; hostless co the van dang build ban moi.
if ($HealthUrl -and $HealthWaitSeconds -gt 0) {
    Step "Doi $HealthUrl (toi da $HealthWaitSeconds giay)"
    $deadline = (Get-Date).AddSeconds($HealthWaitSeconds)
    $ok = $false
    while ((Get-Date) -lt $deadline) {
        try {
            $r = Invoke-RestMethod -Uri $HealthUrl -TimeoutSec 15
            if ($r.ok) { $ok = $true; break }
        } catch { }
        Start-Sleep -Seconds 10
    }
    if ($ok) { Write-Host "   Backend tra ve ok=true." -ForegroundColor Green }
    else { Write-Host "   Chua thay health OK - xem log build tren dashboard hostless." -ForegroundColor Yellow }
}

Write-Host "`n[XONG] Da push $commit. Theo doi build tren hostless, sau do mo trang admin de kiem tra." -ForegroundColor Green
