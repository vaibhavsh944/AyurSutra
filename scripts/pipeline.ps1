$ErrorActionPreference = "Stop"

Write-Host "Running AyurSutra Full Pipeline..." -ForegroundColor Cyan

$root = Split-Path -Parent $PSScriptRoot
$python = Join-Path $root ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) {
    $python = "python"
}

Write-Host "`n1. Ruff Lint & Format Check" -ForegroundColor Yellow
& $python -m ruff check backend ai_service
& $python -m ruff format --check backend ai_service

Write-Host "`n2. MyPy Static Type Check" -ForegroundColor Yellow
& $python -m mypy --explicit-package-bases backend ai_service

Write-Host "`n3. Pytest Unit Tests" -ForegroundColor Yellow
& $python -m pytest

Write-Host "`n4. Frontend Lint, Type-Check, Tests" -ForegroundColor Yellow
Push-Location (Join-Path $root "frontend")
try {
    npm run lint
    npm run type-check
    npm run test
} finally {
    Pop-Location
}

Write-Host "`nAll pipeline checks PASSED!" -ForegroundColor Green
