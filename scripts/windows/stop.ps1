# ==============================================================
#  AI Calling Agent - Stop Services (Windows)
#  Usage: .\scripts\windows\stop.ps1
#
#  This script:
#    1. Stops the PowerShell background jobs (backend + frontend)
#    2. Kills any remaining Python processes that bound to port 8000
#       (uvicorn worker children that survive job teardown)
# ==============================================================

$ProjectRoot = Resolve-Path (Join-Path $PSScriptRoot "..\..")
$RunDir      = Join-Path $ProjectRoot ".run"

function Stop-Service([string]$ServiceName) {
    $PidFile = Join-Path $RunDir "$ServiceName.pid"

    if (-not (Test-Path $PidFile)) {
        Write-Host "[$ServiceName] not running" -ForegroundColor DarkGray
        return
    }

    $savedId = (Get-Content $PidFile -Raw -ErrorAction SilentlyContinue).Trim()

    if (-not $savedId) {
        Remove-Item $PidFile -Force -ErrorAction SilentlyContinue
        Write-Host "[$ServiceName] stale empty pid file removed" -ForegroundColor DarkGray
        return
    }

    $job = Get-Job -Id ([int]$savedId) -ErrorAction SilentlyContinue
    if ($job) {
        Write-Host "[$ServiceName] stopping job $savedId ..." -ForegroundColor Cyan
        Stop-Job   -Id ([int]$savedId) -ErrorAction SilentlyContinue
        Remove-Job -Id ([int]$savedId) -Force -ErrorAction SilentlyContinue
        Write-Host "[$ServiceName] stopped" -ForegroundColor Green
    } else {
        Write-Host "[$ServiceName] job $savedId not found (already stopped)" -ForegroundColor DarkGray
    }

    Remove-Item $PidFile -Force -ErrorAction SilentlyContinue
}

Stop-Service "backend"
Stop-Service "frontend"

# ------------------------------------------------------------------
# Kill any lingering Python processes still bound to port 8000.
# PowerShell background jobs spawn child uvicorn processes that are
# NOT killed when the job is stopped — this causes the "zombie server"
# problem where multiple old instances answer requests after restart.
# ------------------------------------------------------------------
$port8000Pids = (
    netstat -ano |
    Select-String "LISTENING" |
    Select-String ":8000 " |
    ForEach-Object { ($_ -split "\s+")[-1] }
) | Sort-Object -Unique

if ($port8000Pids) {
    Write-Host "[cleanup] Killing processes still on port 8000: $($port8000Pids -join ', ')" -ForegroundColor Yellow
    foreach ($pid in $port8000Pids) {
        try {
            Stop-Process -Id ([int]$pid) -Force -ErrorAction Stop
            Write-Host "[cleanup]   killed PID $pid" -ForegroundColor Green
        } catch {
            Write-Host "[cleanup]   PID $pid already gone" -ForegroundColor DarkGray
        }
    }
} else {
    Write-Host "[cleanup] No lingering processes on port 8000" -ForegroundColor DarkGray
}

Write-Host ""
Write-Host "All services stopped." -ForegroundColor Green
