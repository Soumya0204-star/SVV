"""Collect and sanitize Docker container logs."""

import logging
import re
from typing import Dict, List, Optional

from docker.errors import APIError, DockerException

LOGGER = logging.getLogger(__name__)

SENSITIVE_PATTERNS = [
    re.compile(r"(?i)(password|passwd|secret|token|api[_-]?key)\s*[=:]\s*[^\s,;]+"),
    re.compile(r"(?i)authorization:\s*bearer\s+[^\s]+"),
]


class LogCollector:
    """Collect container logs and redact sensitive tokens."""

    def __init__(self, docker_client) -> None:
        """Store Docker client and prepare error storage."""
        self.docker_client = docker_client
        self.errors: List[str] = []

    def collect(self, tail_lines: int = 100) -> Dict[str, List[str]]:
        """Collect last log lines for each available container."""
        logs: Dict[str, List[str]] = {}

        if self.docker_client is None:
            self.errors.append("Docker client unavailable; cannot collect container logs.")
            return logs

        try:
            containers = self.docker_client.containers.list(all=True)
        except DockerException as exc:
            message = f"Failed to list Docker containers for logs: {exc}"
            LOGGER.error(message)
            self.errors.append(message)
            return logs

        for container in containers:
            try:
                raw = container.logs(tail=tail_lines, timestamps=False)
                decoded = raw.decode("utf-8", errors="replace")
                lines = [self._sanitize_line(line) for line in decoded.splitlines()]
                logs[container.name] = lines[-tail_lines:]
            except (APIError, DockerException, OSError) as exc:
                message = f"Failed to collect logs for container '{container.name}': {exc}"
                LOGGER.warning(message)
                self.errors.append(message)
                logs[container.name] = [f"[log collection error] {exc}"]

        return logs

    def _sanitize_line(self, line: str) -> str:
        """Redact common secrets from one log line."""
        sanitized = line
        for pattern in SENSITIVE_PATTERNS:
            sanitized = pattern.sub("[REDACTED]", sanitized)
        return sanitized
