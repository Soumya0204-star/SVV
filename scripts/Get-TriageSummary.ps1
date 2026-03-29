param(
    [string]$ReportPath = "triage_report.json",
    [switch]$Watch,
    [int]$RefreshSeconds = 3
)

$ErrorActionPreference = "Stop"

function Read-Report {
    param([string]$Path)

    if (-not (Test-Path $Path)) {
        return $null
    }

    try {
        return (Get-Content -Path $Path -Raw) | ConvertFrom-Json
    } catch {
        return $null
    }
}

function Show-Summary {
    param([object]$Report)

    if (-not $Report) {
        Write-Host "Report not found or invalid JSON." -ForegroundColor Yellow
        return
    }

    $summary = $Report.summary
    $recommendations = @($Report.recommendations)
    $classifications = @($Report.classifications)

    $primary = [string]$summary.primary_issue
    $failed = [int]$summary.failed_containers
    $total = [int]$summary.total_containers
    $priority = [string]$summary.fix_priority

    $color = "Green"
    if ($failed -gt 0 -or $priority -eq "high") {
        $color = "Red"
    } elseif ($priority -eq "medium") {
        $color = "Yellow"
    }

    Write-Host ("Timestamp: {0}" -f $Report.timestamp) -ForegroundColor Cyan
    Write-Host ("Primary issue: {0}" -f $primary) -ForegroundColor $color
    Write-Host ("Containers failed: {0}/{1}" -f $failed, $total) -ForegroundColor $color
    Write-Host ("Fix priority: {0}" -f $priority) -ForegroundColor $color

    if ($classifications.Count -gt 0) {
        Write-Host "Top classifications:" -ForegroundColor Magenta
        foreach ($entry in ($classifications | Select-Object -First 3)) {
            $confidence = [math]::Round(([double]$entry.confidence * 100), 1)
            Write-Host ("  - {0} ({1}%)" -f $entry.category, $confidence)
        }
    }

    if ($recommendations.Count -gt 0) {
        Write-Host "Top recommendations:" -ForegroundColor Magenta
        foreach ($item in ($recommendations | Select-Object -First 3)) {
            Write-Host ("  - {0}" -f $item)
        }
    }
}

if (-not $Watch) {
    $report = Read-Report -Path $ReportPath
    Show-Summary -Report $report
    exit 0
}

Write-Host "Watching triage summary. Press Ctrl+C to stop." -ForegroundColor Green
$lastWriteTime = [datetime]::MinValue

while ($true) {
    if (-not (Test-Path $ReportPath)) {
        Write-Host "Waiting for report file..." -ForegroundColor Yellow
        Start-Sleep -Seconds $RefreshSeconds
        continue
    }

    $item = Get-Item $ReportPath
    if ($item.LastWriteTime -gt $lastWriteTime) {
        $lastWriteTime = $item.LastWriteTime
        Clear-Host
        $report = Read-Report -Path $ReportPath
        Show-Summary -Report $report
    }

    Start-Sleep -Seconds $RefreshSeconds
}
