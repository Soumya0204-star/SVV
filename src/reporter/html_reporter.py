"""HTML report generation using Jinja2 templates."""

import json
from pathlib import Path
from typing import Dict

from jinja2 import Environment, FileSystemLoader, select_autoescape

from src.models import TriageReport


class HtmlReporter:
    """Render triage output as a human-readable HTML report."""

    def __init__(self, template_dir: str = "templates") -> None:
        """Initialize Jinja2 environment from template directory."""
        self.environment = Environment(
            loader=FileSystemLoader(template_dir),
            autoescape=select_autoescape(["html", "xml"]),
        )

    def write(self, report: TriageReport, output_path: str) -> str:
        """Render and save report HTML file to disk."""
        template = self.environment.get_template("report_template.html.j2")
        payload = report.to_dict()
        output = Path(output_path)
        live_json_path = output.with_suffix(".json").name
        html = template.render(
            report=payload,
            report_json=json.dumps(payload),
            live_json_path=live_json_path,
        )

        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(html, encoding="utf-8")
        return html
