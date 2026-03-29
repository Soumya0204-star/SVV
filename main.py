"""CLI entry point for Docker Compose Failure Triage Assistant."""

import argparse
import json
import logging
import sys
import time
from typing import Dict, List
from typing import Optional

from src.orchestrator import TriageOrchestrator

LOGGER = logging.getLogger(__name__)


def parse_args(argv: Optional[list] = None) -> argparse.Namespace:
    """Parse command-line options."""
    parser = argparse.ArgumentParser(
        description="Diagnose Docker Compose failures and generate triage reports.",
    )
    parser.add_argument(
        "-f",
        "--file",
        default="compose.yaml",
        help="Path to Compose file (default: compose.yaml)",
    )
    parser.add_argument(
        "--output",
        choices=["json", "html", "both"],
        default="both",
        help="Report output format (default: both)",
    )
    parser.add_argument(
        "--json-path",
        default="triage_report.json",
        help="Output path for JSON report",
    )
    parser.add_argument(
        "--html-path",
        default="triage_report.html",
        help="Output path for HTML report",
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Enable verbose debug logging",
    )
    parser.add_argument(
        "--watch",
        action="store_true",
        help="Continuously rerun triage and refresh reports until interrupted",
    )
    parser.add_argument(
        "--interval",
        type=int,
        default=10,
        help="Seconds between watch iterations (default: 10)",
    )
    parser.add_argument(
        "--stream-jsonl",
        action="store_true",
        help="Emit one JSON object per watch iteration (PowerShell-friendly stream)",
    )
    return parser.parse_args(argv)


def configure_logging(verbose: bool) -> None:
    """Configure root logging level and format."""
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.INFO,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )


def _collect_realtime_signals(payload: Dict[str, object]) -> Dict[str, object]:
    """Extract comparable signal sets for delta output between watch cycles."""
    metadata = payload.get("metadata", {}) if isinstance(payload, dict) else {}
    classifications = payload.get("classifications", []) if isinstance(payload, dict) else []
    containers = payload.get("containers", []) if isinstance(payload, dict) else []

    evidence_signals: List[str] = []
    for item in classifications:
        category = str(item.get("category", "unknown"))
        for line in item.get("evidence", []) or []:
            evidence_signals.append(f"{category} | {line}")

    collector_errors = [str(line) for line in metadata.get("collector_errors", []) or []]
    container_state = {
        str(item.get("name", "unknown")): (
            str(item.get("status", "unknown")),
            int(item.get("exit_code", 0) or 0),
            int(item.get("restart_count", 0) or 0),
        )
        for item in containers
    }

    return {
        "errors": set(collector_errors),
        "evidence": set(evidence_signals),
        "container_state": container_state,
    }


def _print_watch_deltas(
    previous: Optional[Dict[str, object]],
    current: Dict[str, object],
) -> None:
    """Print only new/resolved signals and container state changes."""
    if previous is None:
        print("Realtime baseline captured. Watching for new or resolved signals...")
        return

    previous_errors = previous.get("errors", set())
    current_errors = current.get("errors", set())
    previous_evidence = previous.get("evidence", set())
    current_evidence = current.get("evidence", set())
    previous_state = previous.get("container_state", {})
    current_state = current.get("container_state", {})

    new_errors = sorted(current_errors - previous_errors)
    resolved_errors = sorted(previous_errors - current_errors)
    new_evidence = sorted(current_evidence - previous_evidence)
    resolved_evidence = sorted(previous_evidence - current_evidence)

    changed_containers: List[str] = []
    all_container_names = sorted(set(previous_state.keys()) | set(current_state.keys()))
    for name in all_container_names:
        if previous_state.get(name) != current_state.get(name):
            before = previous_state.get(name)
            after = current_state.get(name)
            changed_containers.append(f"{name}: {before} -> {after}")

    if not (new_errors or resolved_errors or new_evidence or resolved_evidence or changed_containers):
        print("No signal changes in this cycle.")
        return

    if new_errors:
        print("NEW collector errors:")
        for line in new_errors[:10]:
            print(f"  + {line}")

    if resolved_errors:
        print("RESOLVED collector errors:")
        for line in resolved_errors[:10]:
            print(f"  - {line}")

    if new_evidence:
        print("NEW evidence signals:")
        for line in new_evidence[:10]:
            print(f"  + {line}")

    if resolved_evidence:
        print("RESOLVED evidence signals:")
        for line in resolved_evidence[:10]:
            print(f"  - {line}")

    if changed_containers:
        print("CHANGED container states:")
        for line in changed_containers[:10]:
            print(f"  * {line}")


def main(argv: Optional[list] = None) -> int:
    """Run triage workflow and write reports."""
    args = parse_args(argv)
    configure_logging(args.verbose)

    if args.interval < 1:
        LOGGER.error("--interval must be >= 1")
        return 1

    orchestrator = TriageOrchestrator(compose_file=args.file)

    def run_once() -> tuple[dict, dict, dict]:
        report = orchestrator.run()
        outputs = orchestrator.write_reports(
            report=report,
            output_format=args.output,
            json_path=args.json_path,
            html_path=args.html_path,
        )
        payload = report.to_dict()
        summary = payload.get("summary", {})
        return summary, outputs, payload

    try:
        if args.watch:
            LOGGER.info("Watch mode enabled. Refreshing triage every %s seconds.", args.interval)
            LOGGER.info("Press Ctrl+C to stop.")
            previous_signals: Optional[Dict[str, object]] = None
            while True:
                summary, outputs, payload = run_once()
                print("Docker Compose Failure Triage completed.")
                print(json.dumps(summary, indent=2))
                for report_type, path in outputs.items():
                    print(f"{report_type.upper()} report: {path}")

                current_signals = _collect_realtime_signals(payload)
                _print_watch_deltas(previous_signals, current_signals)

                if args.stream_jsonl:
                    event = {
                        "timestamp": payload.get("timestamp"),
                        "summary": summary,
                        "collector_error_count": len(current_signals["errors"]),
                        "evidence_count": len(current_signals["evidence"]),
                    }
                    print(json.dumps(event, separators=(",", ":")))

                previous_signals = current_signals
                time.sleep(args.interval)
        else:
            summary, outputs, _ = run_once()
            print("Docker Compose Failure Triage completed.")
            print(json.dumps(summary, indent=2))
            for report_type, path in outputs.items():
                print(f"{report_type.upper()} report: {path}")
    except KeyboardInterrupt:
        LOGGER.info("Watch mode stopped by user.")
        return 0
    except Exception as exc:  # pragma: no cover - top-level safety net
        LOGGER.exception("Triage failed: %s", exc)
        return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
