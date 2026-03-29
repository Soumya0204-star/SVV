# Docker Compose Failure Triage Assistant

A command-line triage tool for Software Verification and Validation projects that diagnoses Docker Compose failures using logs, exit codes, metrics, and Compose configuration data.

## Features

- Collects runtime diagnostics from Docker containers:
  - Last 100 log lines per container
  - Exit code and restart count
  - CPU and memory usage
  - Compose configuration and missing environment variables
- Classifies failures into:
  - Configuration errors
  - Network errors
  - Dependency readiness issues
- Generates evidence-backed recommendations with confidence scores
- Produces reports in:
  - JSON (machine-readable)
  - HTML (human-friendly)
- Handles common operational errors gracefully:
  - Docker daemon unavailable
  - Missing compose file
  - Malformed YAML
  - Permission errors

## Project Structure

```text
src/
├── __init__.py
├── orchestrator.py
├── models.py
├── collector/
│   ├── config_collector.py
│   ├── exit_code_analyzer.py
│   ├── log_collector.py
│   └── metric_collector.py
├── classifier/
│   ├── base_classifier.py
│   ├── config_classifier.py
│   ├── dependency_classifier.py
│   └── network_classifier.py
├── recommender/
│   ├── evidence_extractor.py
│   └── suggestion_engine.py
└── reporter/
    ├── html_reporter.py
    └── json_reporter.py

templates/
└── report_template.html.j2

examples/
├── config_error/
│   └── docker-compose.yml
├── network_error/
│   └── docker-compose.yml
└── dependency_error/
    └── docker-compose.yml

main.py
requirements.txt
run_tests.py
```

## Requirements

- Python 3.8+
- Docker engine running locally (or in WSL2 on Windows)
- Linux/macOS runtime target (or WSL2)

## Installation

```bash
pip install -r requirements.txt
```

## PowerShell Quickstart (Recommended)

Run everything with one command:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/Start-TriageLive.ps1
```

Optional parameters:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/Start-TriageLive.ps1 -Interval 3 -Port 8010
```

This starts:

- `python main.py --watch ...` for continuous triage refresh
- `python -m http.server ...` for dashboard hosting
- Browser launch to `triage_report.html`

To stop, use the printed PID command from the script output.

Watch only real-time error/signal deltas in terminal:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/Watch-TriageErrors.ps1
```

Show compact triage summary (single snapshot):

```powershell
powershell -ExecutionPolicy Bypass -File scripts/Get-TriageSummary.ps1
```

Show compact triage summary in live mode:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/Get-TriageSummary.ps1 -Watch -RefreshSeconds 3
```

## End-to-End Run Steps (PowerShell)

1. Open PowerShell in project root:

```powershell
cd C:\Users\asus\OneDrive\Desktop\SVV
```

2. Install dependencies:

```powershell
python.exe -m pip install -r requirements.txt
```

3. Start live scanner and dashboard hosting:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/Start-TriageLive.ps1
```

4. Optional: open live terminal-only error delta watcher in another terminal:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/Watch-TriageErrors.ps1
```

5. Optional: open compact live summary in another terminal:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/Get-TriageSummary.ps1 -Watch
```

## Usage

Run triage on current project (default compose file: `compose.yaml`, with fallback to common Compose names):

```bash
python main.py
```

Specify compose file:

```bash
python main.py -f docker-compose.yml
```

Generate only JSON or only HTML:

```bash
python main.py --output json
python main.py --output html
```

Verbose mode:

```bash
python main.py --verbose
```

Real-time refresh mode (reruns triage continuously):

```bash
python main.py --watch
```

Print PowerShell-friendly stream events (JSONL):

```bash
python main.py --watch --stream-jsonl
```

Custom refresh interval (in seconds):

```bash
python main.py --watch --interval 5
```

The HTML dashboard also supports live controls:

- Pause/resume polling
- Manual refresh button
- Poll interval input in seconds
- Fresh/Stale indicator for live data age

Tip: if your browser blocks local-file fetches, serve the project folder with a local HTTP server and open `triage_report.html` from that server URL.

Custom output paths:

```bash
python main.py --json-path reports/triage.json --html-path reports/triage.html
```

## JSON Report Format

The generated JSON follows this structure:

```json
{
  "timestamp": "2026-03-27T00:00:00+00:00",
  "containers": [
    {
      "name": "web",
      "status": "exited",
      "exit_code": 1,
      "restart_count": 2,
      "cpu_percent": 0.0,
      "memory_usage": "12.14 MiB",
      "memory_percent": 0.58
    }
  ],
  "classifications": [
    {
      "category": "configuration_error",
      "confidence": 0.82,
      "affected_containers": ["web"],
      "evidence": ["[web] service requires environment variable API_KEY"],
      "matched_patterns": {}
    }
  ],
  "recommendations": [
    "Add missing environment variables: API_KEY"
  ],
  "summary": {
    "total_containers": 1,
    "failed_containers": 1,
    "primary_issue": "configuration_error",
    "fix_priority": "high"
  }
}
```

## HTML Report

Open the generated HTML report in a browser. It includes:

- Color-coded issue sections (error and warning)
- Confidence progress bars for each classification
- Evidence lines in code blocks
- Numbered recommendations checklist
- Timestamp and project metadata

## Sample Output Snapshots

Terminal summary snapshot:

```text
Docker Compose Failure Triage completed.
{
  "total_containers": 3,
  "failed_containers": 1,
  "primary_issue": "network_error",
  "fix_priority": "high"
}
JSON report: /path/to/triage_report.json
HTML report: /path/to/triage_report.html
```

Scenario test snapshot:

```text
All scenario tests passed.
[
  {
    "scenario": "config_error",
    "classification": "configuration_error",
    "confidence": 0.79,
    "recommendations": ["Add missing environment variables: REQUIRED_API_KEY"]
  }
]
```

## Demo Scenarios

Use the sample compose files in `examples/`:

- `examples/config_error/docker-compose.yml`: unresolved environment variable
- `examples/network_error/docker-compose.yml`: non-existent service host
- `examples/dependency_error/docker-compose.yml`: app starts before database is ready

## Test Runner

Run scenario checks (no Docker daemon required):

```bash
python run_tests.py
```

Covers required scenarios:

1. Config error detection and env-var recommendation
2. Network error detection and service connectivity recommendation
3. Dependency readiness detection and healthcheck/timeout recommendation
4. End-to-end integration flow with mocked Docker API signals

The test output also includes evaluation metrics on labeled scenarios:

- Accuracy
- Macro precision
- Macro recall

## CI

GitHub Actions workflow is included at `.github/workflows/ci.yml`.
It installs dependencies and runs `python run_tests.py` on every push and pull request.

## Notes

- If Docker is unavailable, the tool still performs config-based analysis and returns clear collector error messages in metadata.
- Environment values with sensitive names are redacted.
- Log lines are sanitized for common secret patterns.
