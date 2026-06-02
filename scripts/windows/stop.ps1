# ==============================================================
#  AI Calling Agent - Stop Services (Windows)
#  Usage: .\scripts\windows\stop.ps1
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

Write-Host ""
Write-Host "All services stopped." -ForegroundColor Green
