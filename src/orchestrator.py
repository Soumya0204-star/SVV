"""Main triage orchestration workflow."""

from concurrent.futures import ThreadPoolExecutor
import logging
from pathlib import Path
from typing import Dict, List

import docker
from docker.errors import DockerException

from src.classifier.config_classifier import ConfigClassifier
from src.classifier.dependency_classifier import DependencyClassifier
from src.classifier.network_classifier import NetworkClassifier
from src.collector.config_collector import ConfigCollector
from src.collector.exit_code_analyzer import ExitCodeAnalyzer
from src.collector.log_collector import LogCollector
from src.collector.metric_collector import MetricCollector
from src.models import ClassificationResult, ContainerInfo, TriageReport
from src.recommender.suggestion_engine import SuggestionEngine
from src.reporter.html_reporter import HtmlReporter
from src.reporter.json_reporter import JsonReporter

LOGGER = logging.getLogger(__name__)


class TriageOrchestrator:
    """Coordinate collection, classification, recommendation, and reporting."""

    def __init__(self, compose_file: str = "compose.yaml") -> None:
        """Initialize dependencies and attempt Docker client connection."""
        self.compose_file = self._resolve_compose_file(compose_file)
        self.docker_client = self._create_docker_client()

        self.log_collector = LogCollector(self.docker_client)
        self.metric_collector = MetricCollector(self.docker_client)
        self.exit_code_analyzer = ExitCodeAnalyzer(self.docker_client)
        self.config_collector = ConfigCollector(compose_file=self.compose_file)

        self.classifiers = [
            ConfigClassifier(),
            NetworkClassifier(),
            DependencyClassifier(),
        ]
        self.suggestion_engine = SuggestionEngine()

        self.json_reporter = JsonReporter()
        self.html_reporter = HtmlReporter(template_dir="templates")

    def run(self) -> TriageReport:
        """Execute complete triage flow and return typed report."""
        LOGGER.info("Starting Docker Compose failure triage")
        self._refresh_docker_client_if_needed()

        with ThreadPoolExecutor(max_workers=4) as executor:
            config_future = executor.submit(self.config_collector.collect)
            container_future = executor.submit(self.exit_code_analyzer.collect)
            logs_future = executor.submit(self.log_collector.collect, 100)
            metrics_future = executor.submit(self.metric_collector.collect)

            config, sanitized_env, missing_env_vars = config_future.result()
            container_infos = container_future.result()
            logs_by_container = logs_future.result()
            metrics_by_container = metrics_future.result()

        self._merge_metrics(container_infos, metrics_by_container)

        container_states = {
            container.name: {
                "status": container.status,
                "exit_code": container.exit_code,
                "restart_count": container.restart_count,
            }
            for container in container_infos
        }

        context = {
            "config": config,
            "missing_env_vars": missing_env_vars,
            "sanitized_env": sanitized_env,
            "collector_errors": self._collector_errors(),
            "container_states": container_states,
        }
        classifications = self._classify(logs_by_container, context)
        recommendations = self.suggestion_engine.generate(classifications, context)
        summary = self._build_summary(container_infos, classifications)

        report = TriageReport(
            containers=container_infos,
            classifications=classifications,
            recommendations=recommendations,
            summary=summary,
            metadata={
                "project": Path(self.compose_file).resolve().parent.name,
                "compose_file": str(Path(self.compose_file).resolve()),
                "collector_errors": context["collector_errors"],
                "sanitized_environment": sanitized_env,
                "docker_available": self.docker_client is not None,
            },
        )
        LOGGER.info("Triage completed")
        return report

    def write_reports(
        self,
        report: TriageReport,
        output_format: str = "both",
        json_path: str = "triage_report.json",
        html_path: str = "triage_report.html",
    ) -> Dict[str, str]:
        """Write report files in the requested format(s)."""
        outputs: Dict[str, str] = {}

        if output_format in ("json", "both"):
            self.json_reporter.write(report, json_path)
            outputs["json"] = str(Path(json_path).resolve())

        if output_format in ("html", "both"):
            self.html_reporter.write(report, html_path)
            outputs["html"] = str(Path(html_path).resolve())

        return outputs

    def _create_docker_client(self):
        """Initialize Docker API client with daemon connectivity check."""
        try:
            client = docker.from_env()
            client.ping()
            return client
        except DockerException as exc:
            LOGGER.error(
                "Docker daemon unavailable. Continuing with config-only analysis. Details: %s",
                exc,
            )
            return None

    def _refresh_docker_client_if_needed(self) -> None:
        """Attempt to reconnect Docker client between watch iterations."""
        if self.docker_client is not None:
            return

        client = self._create_docker_client()
        if client is None:
            return

        self.docker_client = client
        self.log_collector.docker_client = client
        self.metric_collector.docker_client = client
        self.exit_code_analyzer.docker_client = client

    def _resolve_compose_file(self, compose_file: str) -> str:
        """Resolve compose file path and apply fallback candidates if needed."""
        requested = Path(compose_file)
        if requested.exists():
            return str(requested)

        candidates = [
            Path("compose.yaml"),
            Path("docker-compose.yml"),
            Path("docker-compose.yaml"),
            Path("compose.yml"),
        ]
        for candidate in candidates:
            if candidate.exists():
                LOGGER.warning(
                    "Requested compose file '%s' was not found. Falling back to '%s'.",
                    compose_file,
                    candidate,
                )
                return str(candidate)

        LOGGER.warning("No compose file was found. Using requested path: %s", compose_file)
        return compose_file

    def _collector_errors(self) -> List[str]:
        """Aggregate all collector errors in a single list."""
        return [
            *self.config_collector.errors,
            *self.exit_code_analyzer.errors,
            *self.log_collector.errors,
            *self.metric_collector.errors,
        ]

    def _classify(
        self,
        logs_by_container: Dict[str, List[str]],
        context: Dict[str, object],
    ) -> List[ClassificationResult]:
        """Run all classifiers and return non-empty results sorted by confidence."""
        results: List[ClassificationResult] = []
        for classifier in self.classifiers:
            result = classifier.classify(logs_by_container, context)
            if result:
                results.append(result)
        return sorted(results, key=lambda item: item.confidence, reverse=True)

    def _merge_metrics(
        self,
        container_infos: List[ContainerInfo],
        metrics_by_container: Dict[str, Dict[str, object]],
    ) -> None:
        """Attach CPU/memory metrics to each container record."""
        for container in container_infos:
            metrics = metrics_by_container.get(container.name, {})
            container.cpu_percent = metrics.get("cpu_percent")
            container.memory_usage = metrics.get("memory_usage")
            container.memory_percent = metrics.get("memory_percent")

    def _build_summary(
        self,
        containers: List[ContainerInfo],
        classifications: List[ClassificationResult],
    ) -> Dict[str, object]:
        """Construct report summary block with issue prioritization."""
        failed = [
            container
            for container in containers
            if container.exit_code != 0 or container.status.lower() in {"exited", "dead"}
        ]

        primary = classifications[0].category if classifications else "unknown"
        fix_priority = "high" if classifications and classifications[0].confidence >= 0.7 else "medium"

        return {
            "total_containers": len(containers),
            "failed_containers": len(failed),
            "primary_issue": primary,
            "fix_priority": fix_priority,
        }
