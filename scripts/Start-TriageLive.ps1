param(
    [int]$Interval = 5,
    [int]$Port = 8000,
    [string]$PythonExe = "python.exe",
    [string]$OutputFormat = "both",
    [switch]$NoBrowser
)

$ErrorActionPreference = "Stop"

$projectRoot = Resolve-Path (Join-Path $PSScriptRoot "..")
Set-Location $projectRoot

try {
    $null = & docker version 2>$null
} catch {
    Write-Warning "Docker does not appear ready yet. Start Docker Desktop and verify with: docker version"
}

$watchArgs = @("main.py", "--watch", "--interval", "$Interval", "--output", "$OutputFormat")
$watchProcess = Start-Process -FilePath $PythonExe -ArgumentList $watchArgs -WorkingDirectory $projectRoot -PassThru

$serverArgs = @("-m", "http.server", "$Port")
$serverProcess = Start-Process -FilePath $PythonExe -ArgumentList $serverArgs -WorkingDirectory $projectRoot -PassThru

$dashboardUrl = "http://localhost:$Port/triage_report.html"
if (-not $NoBrowser) {
    Start-Process $dashboardUrl
}

Write-Host "Live triage started." -ForegroundColor Green
Write-Host "Watch PID: $($watchProcess.Id)"
Write-Host "Server PID: $($serverProcess.Id)"
Write-Host "Dashboard: $dashboardUrl"
Write-Host "Stop both with: Stop-Process -Id $($watchProcess.Id),$($serverProcess.Id)"
