# ==============================================================
#  AI Calling Agent - Restart Services (Windows)
#  Usage:
#    .\scripts\windows\restart.ps1                  # restart both
#    .\scripts\windows\restart.ps1 -BackendPort 8001
# ==============================================================

param(
    [int]$BackendPort  = 8000,
    [int]$FrontendPort = 3000
)

$ScriptsDir = $PSScriptRoot

Write-Host "Restarting all services..." -ForegroundColor Cyan
Write-Host ""

& "$ScriptsDir\stop.ps1"
Write-Host ""
& "$ScriptsDir\start.ps1" -BackendPort $BackendPort -FrontendPort $FrontendPort
