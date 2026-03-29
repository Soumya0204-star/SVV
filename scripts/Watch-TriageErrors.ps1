param(
    [string]$ReportPath = "triage_report.json",
    [int]$PollSeconds = 2
)

$ErrorActionPreference = "Stop"

function Get-Signals {
    param([object]$Report)

    $signals = @()

    if ($Report.metadata -and $Report.metadata.collector_errors) {
        foreach ($line in $Report.metadata.collector_errors) {
            $signals += "collector|$line"
        }
    }

    if ($Report.classifications) {
        foreach ($classification in $Report.classifications) {
            $category = [string]$classification.category
            foreach ($line in ($classification.evidence | Select-Object -First 20)) {
                $signals += "evidence|$category|$line"
            }
        }
    }

    return $signals | Sort-Object -Unique
}

function Show-Diff {
    param(
        [string[]]$Previous,
        [string[]]$Current
    )

    $changes = Compare-Object -ReferenceObject $Previous -DifferenceObject $Current -PassThru -IncludeEqual:$false
    $newItems = $changes | Where-Object { $_.SideIndicator -eq "=>" }
    $resolvedItems = $changes | Where-Object { $_.SideIndicator -eq "<=" }

    if (-not $newItems -and -not $resolvedItems) {
        Write-Host "No signal changes in this cycle." -ForegroundColor DarkGray
        return
    }

    foreach ($item in $newItems) {
        if ($item -like "collector|*") {
            Write-Host ("NEW ERROR: " + $item.Substring(10)) -ForegroundColor Red
        } else {
            Write-Host ("NEW SIGNAL: " + $item) -ForegroundColor Yellow
        }
    }

    foreach ($item in $resolvedItems) {
        if ($item -like "collector|*") {
            Write-Host ("RESOLVED ERROR: " + $item.Substring(10)) -ForegroundColor Green
        } else {
            Write-Host ("RESOLVED SIGNAL: " + $item) -ForegroundColor Cyan
        }
    }
}

$fullPath = Resolve-Path $ReportPath
Write-Host "Watching report: $fullPath" -ForegroundColor Green
Write-Host "Press Ctrl+C to stop." -ForegroundColor Green

$lastWriteTime = [datetime]::MinValue
$previousSignals = @()

while ($true) {
    if (-not (Test-Path $ReportPath)) {
        Write-Host "Report file not found yet: $ReportPath" -ForegroundColor Yellow
        Start-Sleep -Seconds $PollSeconds
        continue
    }

    $file = Get-Item $ReportPath
    if ($file.LastWriteTime -le $lastWriteTime) {
        Start-Sleep -Seconds $PollSeconds
        continue
    }

    $lastWriteTime = $file.LastWriteTime

    try {
        $raw = Get-Content -Path $ReportPath -Raw
        $report = $raw | ConvertFrom-Json
    } catch {
        Write-Host "Failed to parse report JSON. Retrying..." -ForegroundColor Yellow
        Start-Sleep -Seconds $PollSeconds
        continue
    }

    $summary = $report.summary
    $timestamp = [string]$report.timestamp

    Write-Host "`n[$timestamp] primary_issue=$($summary.primary_issue), failed=$($summary.failed_containers)" -ForegroundColor Magenta

    $currentSignals = Get-Signals -Report $report
    Show-Diff -Previous $previousSignals -Current $currentSignals

    $previousSignals = $currentSignals
    Start-Sleep -Seconds $PollSeconds
}
