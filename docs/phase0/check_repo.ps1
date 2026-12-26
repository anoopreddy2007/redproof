param(
    [Parameter(Mandatory=$true)]
    [string]$RepoUrl
)

$tmp = Join-Path $env:TEMP ("redproof_phase0_" + [guid]::NewGuid().ToString("N").Substring(0, 8))
git clone --depth 1 --filter=blob:none $RepoUrl $tmp | Out-Null
$sha = (git -C $tmp rev-parse --short HEAD)

Write-Host "`n=== Repo: $RepoUrl ($sha) ===" -ForegroundColor Cyan

Write-Host "`n--- Static grep (continue-on-error / || true) ---" -ForegroundColor Yellow
Select-String -Path (Join-Path $tmp ".github/workflows/*.y*ml") -Pattern "continue-on-error|\|\|\s*true" -ErrorAction SilentlyContinue

Write-Host "`n--- Redproof scan ---" -ForegroundColor Green
redproof run $tmp --format terminal

Write-Host "`nCleaning up $tmp ..." -ForegroundColor DarkGray
Remove-Item -Recurse -Force $tmp -ErrorAction SilentlyContinue