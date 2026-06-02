# ============================================================
#  AI Calling Agent — Windows PowerShell Startup Script
#  Equivalent of start_services.sh for Windows
# ============================================================

param(
    [int]$BackendPort  = 8000,
    [int]$FrontendPort = 3000
)

$ErrorActionPreference = "Stop"
$ProjectRoot  = $PSScriptRoot
$BackendDir   = Join-Path $ProjectRoot "backend"
$FrontendDir  = Join-Path $ProjectRoot "frontend"
$RunDir       = Join-Path $ProjectRoot ".run"
$LogDir       = Join-Path $ProjectRoot "logs"
$VenvDir      = Join-Path $BackendDir  ".venv"
$VenvPython   = Join-Path $VenvDir     "Scripts\python.exe"
$VenvActivate = Join-Path $VenvDir     "Scripts\Activate.ps1"

New-Item -ItemType Directory -Force -Path $RunDir  | Out-Null
New-Item -ItemType Directory -Force -Path $LogDir  | Out-Null

$Timestamp = Get-Date -Format "yyyyMMdd-HHmmss"

# ─── helpers ────────────────────────────────────────────────
function Is-Running($PidFile) {
    if (-not (Test-Path $PidFile)) { return $false }
    $procId = Get-Content $PidFile -ErrorAction SilentlyContinue
    if (-not $procId) { return $false }
    return $null -ne (Get-Process -Id $procId -ErrorAction SilentlyContinue)
}

# ─── backend ────────────────────────────────────────────────
function Start-Backend {
    $PidFile = Join-Path $RunDir "backend.pid"
    $LogFile = Join-Path $LogDir "backend-$Timestamp.log"

    if (Is-Running $PidFile) {
        $existingProcId = Get-Content $PidFile
        Write-Host "[backend] already running (pid $existingProcId)" -ForegroundColor Yellow
        return
    }

    if (-not (Test-Path $VenvPython)) {
        Write-Host "[backend] ERROR: venv not found at $VenvDir" -ForegroundColor Red
        Write-Host "[backend] Create it with:"
        Write-Host "   cd backend"
        Write-Host "   python -m venv .venv"
        Write-Host "   .\.venv\Scripts\Activate.ps1"
        Write-Host "   pip install -r requirements.txt"
        exit 1
    }

    Write-Host "[backend] starting on port $BackendPort ..." -ForegroundColor Cyan
    Write-Host "[backend] log → $LogFile"

    $proc = Start-Process -FilePath $VenvPython `
        -ArgumentList "-m", "uvicorn", "src.main:app", `
                       "--host", "0.0.0.0", "--port", $BackendPort, "--reload" `
        -WorkingDirectory $BackendDir `
        -RedirectStandardOutput $LogFile `
        -RedirectStandardError  "$LogDir\backend-err-$Timestamp.log" `
        -NoNewWindow `
        -PassThru

    $proc.Id | Set-Content $PidFile
    $procId = $proc.Id
    Write-Host "[backend] pid $procId" -ForegroundColor Green
}

# ─── frontend ───────────────────────────────────────────────
function Start-Frontend {
    $PidFile = Join-Path $RunDir "frontend.pid"
    $LogFile = Join-Path $LogDir "frontend-$Timestamp.log"

    if (Is-Running $PidFile) {
        $existingProcId = Get-Content $PidFile
        Write-Host "[frontend] already running (pid $existingProcId)" -ForegroundColor Yellow
        return
    }

    if (-not (Test-Path (Join-Path $FrontendDir "node_modules"))) {
        Write-Host "[frontend] ERROR: node_modules missing." -ForegroundColor Red
        Write-Host "[frontend] Run:  cd frontend && npm install"
        exit 1
    }

    Write-Host "[frontend] starting on port $FrontendPort ..." -ForegroundColor Cyan
    Write-Host "[frontend] log → $LogFile"

    $env:PORT = $FrontendPort

    $proc = Start-Process -FilePath "npm" `
        -ArgumentList "run", "dev" `
        -WorkingDirectory $FrontendDir `
        -RedirectStandardOutput $LogFile `
        -RedirectStandardError  "$LogDir\frontend-err-$Timestamp.log" `
        -NoNewWindow `
        -PassThru

    $proc.Id | Set-Content $PidFile
    $procId = $proc.Id
    Write-Host "[frontend] pid $procId" -ForegroundColor Green
}

# ─── main ───────────────────────────────────────────────────
Start-Backend
Start-Frontend

Write-Host ""
Write-Host "Services started." -ForegroundColor Green
Write-Host "  backend  → http://localhost:$BackendPort"
Write-Host "  frontend → http://localhost:$FrontendPort"
Write-Host ""
Write-Host "Tail logs with:"
Write-Host "  Get-Content $LogDir\backend.log  -Wait"
Write-Host "  Get-Content $LogDir\frontend.log -Wait"
