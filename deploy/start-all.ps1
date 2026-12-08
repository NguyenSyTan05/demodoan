<#
  Khởi động toàn bộ ClassBridge để demo qua Cloudflare Tunnel (tên miền classbridgedtu.id.vn).
  Chạy từ thư mục gốc dự án:   powershell -ExecutionPolicy Bypass -File deploy\start-all.ps1
  Tuỳ chọn:  -SkipBuild   (bỏ qua `npm run build` khi frontend chưa đổi)
             -NoTunnel    (chỉ chạy dịch vụ, ví dụ để thử trên localhost)
             -NoFrontend  (không build/chạy frontend trên PC: dùng khi frontend nằm trên Vercel, xem README mục 7)
             -NoRestart   (tắt tự khởi động lại: mặc định mỗi dịch vụ tự chạy lại sau 5 giây nếu bất ngờ dừng)

  Điều kiện: đã làm xong deploy\README.md (cài cloudflared, tạo tunnel, backend\.env, frontend\.env.production.local).
  Script KHÔNG in giá trị bí mật. SECRET_KEY của ai-service được lấy từ backend\.env để hai bên luôn trùng nhau.
#>
param([switch]$SkipBuild, [switch]$NoTunnel, [switch]$NoFrontend, [switch]$NoRestart)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$envFile = Join-Path $root "backend\.env"
if (-not (Test-Path $envFile)) { throw "Thiếu backend\.env (xem deploy\README.md)" }

# Lấy SECRET_KEY từ backend\.env (không in ra màn hình)
$line = Get-Content $envFile | Where-Object { $_ -match '^\s*SECRET_KEY\s*=' } | Select-Object -First 1
if (-not $line) { throw "backend\.env chưa có SECRET_KEY" }
$secret = ($line -replace '^\s*SECRET_KEY\s*=\s*', '').Trim().Trim('"').Trim("'")
if ($secret.Length -lt 32) { throw "SECRET_KEY trong backend\.env phải dài tối thiểu 32 ký tự" }

function Start-Window($title, $workdir, $command) {
    # Mỗi dịch vụ một cửa sổ PowerShell riêng, giữ mở để xem log.
    # Mặc định bọc trong vòng lặp: dịch vụ dừng bất ngờ (lỗi, bị tắt) thì tự chạy lại sau 5 giây, lỗi vẫn hiện ngay phía trên.
    # Đóng cửa sổ để dừng hẳn.
    $body = if ($NoRestart) { $command } else {
        "while (`$true) { $command; Write-Host ('[' + (Get-Date -Format 'HH:mm:ss') + '] Service stopped; restarting in 5 seconds. Close this window to stop it for good.') -ForegroundColor Yellow; Start-Sleep 5 }"
    }
    Start-Process powershell -ArgumentList @(
        "-NoExit", "-ExecutionPolicy", "Bypass", "-Command",
        "`$host.UI.RawUI.WindowTitle = '$title'; Set-Location '$workdir'; $body"
    ) | Out-Null
}

$venvB = Join-Path $root "backend\.venv\Scripts\Activate.ps1"
$venvA_local = Join-Path $root "ai-service\.venv\Scripts\Activate.ps1"
$venvA_parent = Join-Path (Split-Path -Parent $root) ".venv\Scripts\Activate.ps1"
# Chỉ kích hoạt venv khi nó thật sự có thư viện (venv rỗng/chưa cài làm dịch vụ không khởi động được: dùng Python hệ thống).
function Test-Venv($activate, $module, [switch]$RequireCuda) {
    if (-not (Test-Path $activate)) { return $false }
    $py = Join-Path (Split-Path -Parent $activate) "python.exe"
    if (-not (Test-Path $py)) { return $false }
    # PowerShell 5.1 + $ErrorActionPreference=Stop biến stderr của python (khi import lỗi) thành lỗi dừng script: tạm đặt Continue.
    $prev = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    $ok = $false
    $code = if ($RequireCuda) { "import $module, torch; raise SystemExit(0 if torch.cuda.is_available() else 1)" } else { "import $module" }
    try { & $py -c $code *> $null; $ok = ($LASTEXITCODE -eq 0) } catch { $ok = $false } finally { $ErrorActionPreference = $prev }
    return $ok
}
$actB = if (Test-Venv $venvB "waitress") { "& '$venvB'; " } else { "" }
# Ưu tiên venv có CUDA (torch.cuda.is_available()) cho ai-service để cả Whisper và NLLB-200 chạy GPU RTX.
$actA = ""
foreach ($cand in @($venvA_local, $venvA_parent)) {
    if (Test-Venv $cand "uvicorn" -RequireCuda) {
        $actA = "& '$cand'; "
        Write-Host "ai-service: chọn venv CUDA -> $cand"
        break
    }
}
if (-not $actA) {
    foreach ($cand in @($venvA_local, $venvA_parent)) {
        if (Test-Venv $cand "uvicorn") {
            $actA = "& '$cand'; "
            Write-Host "ai-service: chọn venv CPU (không có CUDA) -> $cand"
            break
        }
    }
}
if (-not $actA) { Write-Host "ai-service: venv trống hoặc không có -> dùng Python hệ thống." }
if (-not $actB) { Write-Host "backend: venv trống hoặc không có -> dùng Python hệ thống." }

# 1) Flask: đứng sau tunnel nên TRUST_PROXY=1; chỉ nghe localhost
Start-Window "ClassBridge - Flask :5000" (Join-Path $root "backend") `
    "$actB`$env:TRUST_PROXY='1'; python serve.py"

# 2) ai-service: SECRET_KEY phải giống Flask; chỉ nhận origin của frontend.
#    Đặt biến môi trường ở tiến trình cha rồi để cửa sổ con kế thừa, KHÔNG nhúng khóa vào dòng lệnh
#    (dòng lệnh của tiến trình hiện trong Task Manager / Win32_Process).
$env:SECRET_KEY = $secret
$env:FLASK_API_URL = "http://127.0.0.1:5000"
# Luôn cho phép localhost:4000 để thử trên máy, kể cả khi bật tunnel.
$env:AI_ALLOWED_ORIGINS = if ($NoTunnel) { "http://localhost:4000" } else { "https://app.classbridgedtu.id.vn,http://localhost:4000" }
Start-Window "ClassBridge - AI :8000" (Join-Path $root "ai-service") `
    "${actA}python -m uvicorn main:app --host 127.0.0.1 --port 8000"
Remove-Item Env:SECRET_KEY, Env:FLASK_API_URL, Env:AI_ALLOWED_ORIGINS -ErrorAction SilentlyContinue

# 3) Frontend: bản build production (KHÔNG dùng npm run dev khi truy cập qua tên miền)
$fe = Join-Path $root "frontend"
if ($NoFrontend) {
    Write-Host "Bỏ qua frontend trên PC (-NoFrontend): frontend chạy trên Vercel."
} else {
    if (-not $SkipBuild) {
        Write-Host "Đang build frontend (có thể mất 1-3 phút)..."
        Push-Location $fe; npm run build; $code = $LASTEXITCODE; Pop-Location
        if ($code -ne 0) { throw "npm run build thất bại" }
    }
    Start-Window "ClassBridge - Frontend :4000" $fe "npm start"
}

# 4) Cloudflare Tunnel
if (-not $NoTunnel) {
    $cf = (Get-Command cloudflared -ErrorAction SilentlyContinue).Source
    if (-not $cf) {
        foreach ($candidate in @("C:\Program Files (x86)\cloudflared\cloudflared.exe", "C:\Program Files\cloudflared\cloudflared.exe")) {
            if (Test-Path $candidate) { $cf = $candidate; break }
        }
    }
    if (-not $cf) { throw "Chưa cài cloudflared (xem deploy\README.md bước 1)" }
    Start-Window "ClassBridge - Tunnel" $root "& '$cf' tunnel run classbridge"
}

Write-Host ""
Write-Host "Đã mở các cửa sổ dịch vụ. Chờ ai-service nạp model (vài phút lần đầu) rồi chạy:"
Write-Host "  powershell -File deploy\check-health.ps1"
