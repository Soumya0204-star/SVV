"""JSON report generation for triage output."""

import json
from pathlib import Path
from typing import Dict

from src.models import TriageReport


class JsonReporter:
    """Serialize triage results to JSON files."""

    def write(self, report: TriageReport, output_path: str) -> Dict[str, object]:
        """Write JSON report to disk and return dictionary payload."""
        payload = report.to_dict()
        path = Path(output_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2)
        return payload
