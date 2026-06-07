# ==============================================================
#  AI Calling Agent - Start Services (Windows)
#  Usage:
#    .\scripts\windows\start.ps1
#    .\scripts\windows\start.ps1 -BackendPort 8001 -FrontendPort 3001
# ==============================================================

param(
    [int]$BackendPort  = 8000,
    [int]$FrontendPort = 3000
)

$ProjectRoot = Resolve-Path (Join-Path $PSScriptRoot "..\..")
$BackendDir  = Join-Path $ProjectRoot "backend"
$FrontendDir = Join-Path $ProjectRoot "frontend"
$RunDir      = Join-Path $ProjectRoot ".run"
$LogDir      = Join-Path $ProjectRoot "logs"
$VenvPython  = Join-Path $BackendDir ".venv\Scripts\python.exe"

New-Item -ItemType Directory -Force -Path $RunDir | Out-Null
New-Item -ItemType Directory -Force -Path $LogDir | Out-Null

$Timestamp = Get-Date -Format "yyyyMMdd-HHmmss"

function Test-ServiceRunning([string]$ServiceName) {
    $PidFile = Join-Path $RunDir "$ServiceName.pid"
    if (-not (Test-Path $PidFile)) { return $false }
    $savedId = (Get-Content $PidFile -Raw -ErrorAction SilentlyContinue).Trim()
    if (-not $savedId) { return $false }
    return ($null -ne (Get-Job -Id ([int]$savedId) -ErrorAction SilentlyContinue | Where-Object { $_.State -eq 'Running' }))
}

function Start-Backend {
    if (Test-ServiceRunning "backend") {
        $savedId = (Get-Content (Join-Path $RunDir "backend.pid")).Trim()
        Write-Host "[backend] already running (job $savedId)" -ForegroundColor Yellow
        return
    }

    if (-not (Test-Path $VenvPython)) {
        Write-Host "[backend] ERROR: venv not found" -ForegroundColor Red
        Write-Host "  Fix: cd backend; python -m venv .venv; .\.venv\Scripts\pip install -r requirements.txt"
        exit 1
    }

    $LogFile = Join-Path $LogDir "backend-$Timestamp.log"
    Write-Host "[backend] starting on port $BackendPort ..." -ForegroundColor Cyan

    $job = Start-Job -ScriptBlock {
        param($python, $dir, $port, $log)
        Set-Location $dir
        & $python -m uvicorn src.main:app --host 0.0.0.0 --port $port --reload *>> $log
    } -ArgumentList $VenvPython, $BackendDir, $BackendPort, $LogFile

    "$($job.Id)" | Set-Content (Join-Path $RunDir "backend.pid")
    Write-Host "[backend] job $($job.Id)  log: $LogFile" -ForegroundColor Green

    Write-Host "[backend] waiting 4s for startup..." -ForegroundColor DarkGray
    Start-Sleep -Seconds 4

    try {
        $r = Invoke-WebRequest "http://localhost:$BackendPort/health" -UseBasicParsing -TimeoutSec 3 -ErrorAction Stop
        Write-Host "[backend] health OK ($($r.StatusCode))" -ForegroundColor Green
    } catch {
        Write-Host "[backend] not yet responding - check $LogFile" -ForegroundColor Yellow
    }
}

function Start-Frontend {
    if (Test-ServiceRunning "frontend") {
        $savedId = (Get-Content (Join-Path $RunDir "frontend.pid")).Trim()
        Write-Host "[frontend] already running (job $savedId)" -ForegroundColor Yellow
        return
    }

    if (-not (Test-Path (Join-Path $FrontendDir "node_modules"))) {
        Write-Host "[frontend] ERROR: node_modules missing" -ForegroundColor Red
        Write-Host "  Fix: cd frontend; npm install"
        exit 1
    }

    $LogFile = Join-Path $LogDir "frontend-$Timestamp.log"
    Write-Host "[frontend] starting on port $FrontendPort ..." -ForegroundColor Cyan

    $job = Start-Job -ScriptBlock {
        param($dir, $port, $log)
        $env:PORT = $port
        Set-Location $dir
        npm run dev *>> $log
    } -ArgumentList $FrontendDir, "$FrontendPort", $LogFile

    "$($job.Id)" | Set-Content (Join-Path $RunDir "frontend.pid")
    Write-Host "[frontend] job $($job.Id)  log: $LogFile" -ForegroundColor Green

    Write-Host "[frontend] waiting 8s for Next.js to compile..." -ForegroundColor DarkGray
    Start-Sleep -Seconds 8

    try {
        $r = Invoke-WebRequest "http://localhost:$FrontendPort" -UseBasicParsing -TimeoutSec 5 -ErrorAction Stop
        Write-Host "[frontend] responding OK ($($r.StatusCode))" -ForegroundColor Green
    } catch {
        Write-Host "[frontend] still compiling - check $LogFile" -ForegroundColor Yellow
    }
}

Start-Backend
Write-Host ""
Start-Frontend

Write-Host ""
Write-Host "========================================" -ForegroundColor Green
Write-Host " Services started!" -ForegroundColor Green
Write-Host " Backend   http://localhost:$BackendPort" -ForegroundColor White
Write-Host " Frontend  http://localhost:$FrontendPort" -ForegroundColor White
Write-Host "========================================" -ForegroundColor Green
Write-Host ""
Write-Host "Commands:"
Write-Host "  Stop:    .\scripts\windows\stop.ps1"
Write-Host "  Restart: .\scripts\windows\restart.ps1"
Write-Host "  Jobs:    Get-Job"
Write-Host "  Log:     Get-Content '$LogDir\backend-$Timestamp.log' -Wait"
