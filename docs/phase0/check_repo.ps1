param(
    [Parameter(Mandatory=$true)]
    [string]$RepoUrl
)

$tmp = Join-Path $env:TEMP ("redproof_phase0_" + [guid]::NewGuid().ToString("N").Substring(0, 8))

# Stage 1: Clone metadata only and checkout just .github/workflows
git clone --depth 1 --filter=blob:none --no-checkout $RepoUrl $tmp | Out-Null
git -C $tmp sparse-checkout init --cone | Out-Null
git -C $tmp sparse-checkout set .github/workflows | Out-Null
git -C $tmp checkout | Out-Null

$sha = (git -C $tmp rev-parse --short HEAD)
Write-Host "`n=== Repo: $RepoUrl ($sha) ===" -ForegroundColor Cyan

Write-Host "`n--- Static grep (continue-on-error / || true) ---" -ForegroundColor Yellow
Select-String -Path (Join-Path $tmp ".github/workflows/*.y*ml") -Pattern "continue-on-error|\|\|\s*true" -ErrorAction SilentlyContinue

# Fast pre-check: skip full checkout if no supported gates exist
$hasGate = Select-String -Path (Join-Path $tmp ".github/workflows/*.y*ml") -Pattern "\b(pytest|ruff|mypy|jest|eslint|tsc|gitleaks)\b" -Quiet -ErrorAction SilentlyContinue
if (-not $hasGate) {
    Write-Host "`n--- Redproof scan ---" -ForegroundColor Green
    Write-Host "No supported gates (pytest, ruff, mypy) found (skipped full checkout)"
    Remove-Item -Recurse -Force $tmp -ErrorAction SilentlyContinue
    exit 0
}

# Stage 2: Gates found — pull the rest of the working tree
git -C $tmp sparse-checkout disable | Out-Null

Write-Host "`n--- Redproof scan ---" -ForegroundColor Green
redproof run $tmp --format terminal

Write-Host "`nCleaning up $tmp ..." -ForegroundColor DarkGray
Remove-Item -Recurse -Force $tmp -ErrorAction SilentlyContinue