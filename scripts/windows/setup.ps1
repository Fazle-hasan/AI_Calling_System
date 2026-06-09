# ==============================================================
#  AI Calling Agent - One-time local setup (Windows)
#  Usage:
#    .\scripts\windows\setup.ps1
#    .\scripts\windows\setup.ps1 -SkipEnv
#    .\scripts\windows\setup.ps1 -SkipVerify
# ==============================================================

param(
    [switch]$SkipEnv,
    [switch]$SkipVerify
)

$ErrorActionPreference = "Stop"

$ProjectRoot = Resolve-Path (Join-Path $PSScriptRoot "..\..")
$BackendDir  = Join-Path $ProjectRoot "backend"
$FrontendDir = Join-Path $ProjectRoot "frontend"
$VenvDir     = Join-Path $BackendDir ".venv"
$VenvPython  = Join-Path $VenvDir "Scripts\python.exe"
$VenvPip     = Join-Path $VenvDir "Scripts\pip.exe"

function Require-Command([string]$Name) {
    if (-not (Get-Command $Name -ErrorAction SilentlyContinue)) {
        Write-Host "[setup] ERROR: '$Name' not found. Install it and re-run." -ForegroundColor Red
        exit 1
    }
}

Write-Host "[setup] project root: $ProjectRoot" -ForegroundColor Cyan
Write-Host ""

Require-Command python
Require-Command node
Require-Command npm

$pyVersion = & python -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')"
$pyParts   = $pyVersion.Split(".")
if ([int]$pyParts[0] -lt 3 -or ([int]$pyParts[0] -eq 3 -and [int]$pyParts[1] -lt 11)) {
    Write-Host "[setup] ERROR: Python 3.11+ required (found $pyVersion)" -ForegroundColor Red
    exit 1
}
Write-Host "[setup] python $pyVersion OK" -ForegroundColor Green

$nodeVersion = node -p "process.versions.node"
Write-Host "[setup] node $nodeVersion OK" -ForegroundColor Green
Write-Host ""

if (-not $SkipEnv) {
    $envFile = Join-Path $ProjectRoot ".env"
    $envExample = Join-Path $ProjectRoot ".env.example"

    if (Test-Path $envFile) {
        Write-Host "[setup] .env already exists — leaving unchanged" -ForegroundColor Yellow
    } else {
        if (-not (Test-Path $envExample)) {
            Write-Host "[setup] ERROR: .env.example not found" -ForegroundColor Red
            exit 1
        }
        Copy-Item $envExample $envFile
        Write-Host "[setup] copied .env.example → .env (edit with your keys)" -ForegroundColor Green
    }
} else {
    Write-Host "[setup] skipping .env copy (-SkipEnv)" -ForegroundColor DarkGray
}
Write-Host ""

Write-Host "[setup] backend: creating venv at backend\.venv" -ForegroundColor Cyan
if (-not (Test-Path $VenvDir)) {
    Push-Location $BackendDir
    python -m venv .venv
    Pop-Location
    Write-Host "[setup] venv created" -ForegroundColor Green
} else {
    Write-Host "[setup] venv already exists — reusing" -ForegroundColor Yellow
}

Write-Host "[setup] backend: pip install -r requirements.txt" -ForegroundColor Cyan
& $VenvPip install -r (Join-Path $BackendDir "requirements.txt")
Write-Host ""

Write-Host "[setup] frontend: npm install" -ForegroundColor Cyan
Push-Location $FrontendDir
npm install
Pop-Location
Write-Host ""

if (-not $SkipVerify) {
    Write-Host "[setup] verifying backend imports" -ForegroundColor Cyan
    Push-Location $BackendDir
    $routeCount = & $VenvPython -c "from src.main import app; print(len(app.routes))"
    Pop-Location
    Write-Host "[setup] backend OK — $routeCount routes" -ForegroundColor Green
    Write-Host ""
}

Write-Host "========================================" -ForegroundColor Green
Write-Host " Setup complete." -ForegroundColor Green
Write-Host "========================================" -ForegroundColor Green
Write-Host ""
Write-Host "Next steps:"
Write-Host "  1. Edit .env with your API keys (see .env.example tiers)"
Write-Host "  2. Tier 2+: run Supabase migrations in SQL editor"
Write-Host "     - supabase/migrations/001_init.sql"
Write-Host "     - supabase/migrations/002_plivo_to_vapi.sql"
Write-Host "  3. Start services: .\scripts\windows\start.ps1"
Write-Host ""
Write-Host "Full guide: SETUP.md and scripts/SETUP.md"
