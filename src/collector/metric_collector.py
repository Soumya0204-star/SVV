"""Collect CPU and memory metrics for Docker containers."""

import logging
import re
import subprocess
from typing import Dict, Optional

from docker.errors import APIError, DockerException

LOGGER = logging.getLogger(__name__)


class MetricCollector:
    """Collect Docker stats with API and CLI fallback."""

    def __init__(self, docker_client) -> None:
        """Store Docker client and prepare error storage."""
        self.docker_client = docker_client
        self.errors = []

    def collect(self) -> Dict[str, Dict[str, Optional[float]]]:
        """Return CPU and memory metrics keyed by container name."""
        metrics: Dict[str, Dict[str, Optional[float]]] = {}

        if self.docker_client is None:
            self.errors.append("Docker client unavailable; trying CLI metrics fallback.")
            return self._collect_via_cli()

        try:
            containers = self.docker_client.containers.list(all=True)
            for container in containers:
                try:
                    stat = container.stats(stream=False)
                    metrics[container.name] = self._parse_api_stats(stat)
                except (APIError, DockerException, KeyError, ValueError) as exc:
                    message = f"Metrics API failed for '{container.name}': {exc}"
                    LOGGER.warning(message)
                    self.errors.append(message)
        except DockerException as exc:
            message = f"Failed listing containers for metrics: {exc}"
            LOGGER.warning(message)
            self.errors.append(message)

        if not metrics:
            fallback = self._collect_via_cli()
            metrics.update(fallback)
        return metrics

    def _parse_api_stats(self, stat: Dict[str, object]) -> Dict[str, Optional[float]]:
        """Compute CPU/memory percentages from Docker stats payload."""
        cpu_stats = stat.get("cpu_stats", {})
        precpu_stats = stat.get("precpu_stats", {})

        cpu_delta = (
            cpu_stats.get("cpu_usage", {}).get("total_usage", 0)
            - precpu_stats.get("cpu_usage", {}).get("total_usage", 0)
        )
        system_delta = (
            cpu_stats.get("system_cpu_usage", 0)
            - precpu_stats.get("system_cpu_usage", 0)
        )
        online_cpus = cpu_stats.get("online_cpus") or len(
            cpu_stats.get("cpu_usage", {}).get("percpu_usage", [])
        )

        cpu_percent = None
        if system_delta > 0 and cpu_delta >= 0 and online_cpus:
            cpu_percent = (cpu_delta / system_delta) * online_cpus * 100.0

        memory_stats = stat.get("memory_stats", {})
        used = memory_stats.get("usage", 0)
        limit = memory_stats.get("limit", 0)
        memory_percent = (used / limit * 100.0) if limit else None

        return {
            "cpu_percent": round(cpu_percent, 2) if cpu_percent is not None else None,
            "memory_usage": self._format_bytes(used),
            "memory_percent": round(memory_percent, 2) if memory_percent is not None else None,
        }

    def _collect_via_cli(self) -> Dict[str, Dict[str, Optional[float]]]:
        """Fallback metric collection using docker stats command."""
        metrics: Dict[str, Dict[str, Optional[float]]] = {}
        command = [
            "docker",
            "stats",
            "--no-stream",
            "--format",
            "{{.Name}}|{{.CPUPerc}}|{{.MemUsage}}|{{.MemPerc}}",
        ]
        try:
            result = subprocess.run(
                command,
                check=True,
                capture_output=True,
                text=True,
            )
        except (FileNotFoundError, subprocess.SubprocessError) as exc:
            message = f"CLI metrics fallback failed: {exc}"
            LOGGER.warning(message)
            self.errors.append(message)
            return metrics

        for line in result.stdout.splitlines():
            parts = line.split("|")
            if len(parts) != 4:
                continue
            name, cpu_raw, mem_usage_raw, mem_percent_raw = parts
            metrics[name] = {
                "cpu_percent": self._parse_percent(cpu_raw),
                "memory_usage": mem_usage_raw.split("/")[0].strip(),
                "memory_percent": self._parse_percent(mem_percent_raw),
            }
        return metrics

    def _parse_percent(self, raw: str) -> Optional[float]:
        """Parse percentage text such as '12.4%'."""
        match = re.search(r"([\d.]+)", raw)
        return float(match.group(1)) if match else None

    def _format_bytes(self, size_bytes: float) -> str:
        """Format byte value to human-readable string."""
        units = ["B", "KiB", "MiB", "GiB", "TiB"]
        value = float(size_bytes)
        for unit in units:
            if value < 1024.0 or unit == units[-1]:
                return f"{value:.2f} {unit}"
            value /= 1024.0
        return f"{size_bytes} B"
