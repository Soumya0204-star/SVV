"""Collect container state fields such as exit code and restart count."""

import logging
from typing import List

from docker.errors import DockerException

from src.models import ContainerInfo

LOGGER = logging.getLogger(__name__)


class ExitCodeAnalyzer:
    """Collect container runtime statuses from Docker API."""

    def __init__(self, docker_client) -> None:
        """Store Docker client and initialize error list."""
        self.docker_client = docker_client
        self.errors: List[str] = []

    def collect(self) -> List[ContainerInfo]:
        """Return one ContainerInfo object per Docker container."""
        containers_info: List[ContainerInfo] = []

        if self.docker_client is None:
            self.errors.append("Docker client unavailable; cannot inspect container states.")
            return containers_info

        try:
            containers = self.docker_client.containers.list(all=True)
        except DockerException as exc:
            message = f"Failed to list containers for state analysis: {exc}"
            LOGGER.error(message)
            self.errors.append(message)
            return containers_info

        for container in containers:
            try:
                state = container.attrs.get("State", {})
                containers_info.append(
                    ContainerInfo(
                        name=container.name,
                        status=state.get("Status", container.status),
                        exit_code=int(state.get("ExitCode", 0) or 0),
                        restart_count=int(container.attrs.get("RestartCount", 0) or 0),
                    )
                )
            except (TypeError, ValueError, KeyError) as exc:
                message = f"Failed parsing state for '{container.name}': {exc}"
                LOGGER.warning(message)
                self.errors.append(message)

        return containers_info
