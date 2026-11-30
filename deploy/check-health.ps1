<#
  Kiểm tra nhanh 3 dịch vụ, cả qua localhost lẫn qua tên miền.
  powershell -ExecutionPolicy Bypass -File deploy\check-health.ps1
#>
param([switch]$NoFrontend)   # frontend nằm trên Vercel: bỏ kiểm tra cổng 4000 trên PC
$domain = "classbridgedtu.id.vn"
$checks = @(
    @{ Name = "Flask (local)";    Url = "http://127.0.0.1:5000/" },
    @{ Name = "AI (local)";       Url = "http://127.0.0.1:8000/healthz" },
    @{ Name = "Frontend (local)"; Url = "http://localhost:4000/" },
    @{ Name = "Flask (domain)";    Url = "https://api.$domain/" },
    @{ Name = "AI (domain)";       Url = "https://ai.$domain/healthz" },
    @{ Name = "Frontend (domain)"; Url = "https://app.$domain/" }
)
if ($NoFrontend) { $checks = $checks | Where-Object { $_.Name -ne "Frontend (local)" } }
$fail = 0
foreach ($c in $checks) {
    try {
        $r = Invoke-WebRequest -Uri $c.Url -UseBasicParsing -TimeoutSec 15
        Write-Host ("[ OK ] {0,-18} {1}  ({2})" -f $c.Name, $c.Url, $r.StatusCode) -ForegroundColor Green
    } catch {
        $fail++
        Write-Host ("[LỖI ] {0,-18} {1}  -> {2}" -f $c.Name, $c.Url, $_.Exception.Message) -ForegroundColor Red
    }
}
if ($fail -eq 0) { Write-Host "`nTất cả dịch vụ đang chạy." -ForegroundColor Green } else { exit 1 }
