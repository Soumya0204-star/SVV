"""Collect Docker Compose configuration and environment context."""

import logging
import os
import re
from pathlib import Path
from typing import Dict, List, Tuple

import yaml

LOGGER = logging.getLogger(__name__)

SAFE_ENV_ALLOWLIST = {
    "PATH",
    "PYTHONPATH",
    "PYTHONUNBUFFERED",
    "DOCKER_HOST",
    "DOCKER_TLS_VERIFY",
    "DOCKER_CERT_PATH",
}
SENSITIVE_KEYWORDS = ["SECRET", "PASSWORD", "TOKEN", "KEY", "CREDENTIAL"]
ENV_PATTERN = re.compile(r"\$\{([^}:]+)(?::[^}]*)?}")


class ConfigCollector:
    """Parse Compose YAML and extract sanitized environment details."""

    def __init__(self, compose_file: str = "docker-compose.yml") -> None:
        """Store compose file path and initialize error collection."""
        self.compose_file = Path(compose_file)
        self.errors: List[str] = []

    def collect(self) -> Tuple[Dict[str, object], Dict[str, str], List[str]]:
        """Return parsed compose config, sanitized env, and missing vars."""
        config = self._parse_compose_file()
        missing_variables = self._find_missing_variables(config)
        sanitized_env = self._collect_sanitized_env()
        return config, sanitized_env, missing_variables

    def _parse_compose_file(self) -> Dict[str, object]:
        """Load compose YAML safely with explicit error handling."""
        if not self.compose_file.exists():
            message = f"Compose file not found: {self.compose_file}"
            LOGGER.error(message)
            self.errors.append(message)
            return {}

        try:
            with self.compose_file.open("r", encoding="utf-8") as handle:
                content = yaml.safe_load(handle) or {}
            if not isinstance(content, dict):
                message = "Compose file must define a top-level mapping object."
                LOGGER.error(message)
                self.errors.append(message)
                return {}
            return content
        except PermissionError as exc:
            message = f"Permission denied reading compose file: {exc}"
            LOGGER.error(message)
            self.errors.append(message)
            return {}
        except yaml.YAMLError as exc:
            message = f"Malformed compose YAML: {exc}"
            LOGGER.error(message)
            self.errors.append(message)
            return {}
        except OSError as exc:
            message = f"Failed reading compose file: {exc}"
            LOGGER.error(message)
            self.errors.append(message)
            return {}

    def _find_missing_variables(self, config: Dict[str, object]) -> List[str]:
        """Detect unresolved ${VAR} variables in compose config."""
        serialized = yaml.safe_dump(config) if config else ""
        candidates = set(ENV_PATTERN.findall(serialized))
        missing = sorted([item for item in candidates if os.getenv(item) is None])
        return missing

    def _collect_sanitized_env(self) -> Dict[str, str]:
        """Return sanitized environment variables for diagnostics context."""
        sanitized: Dict[str, str] = {}
        for key, value in os.environ.items():
            if key in SAFE_ENV_ALLOWLIST:
                sanitized[key] = value
                continue
            if any(token in key.upper() for token in SENSITIVE_KEYWORDS):
                sanitized[key] = "[REDACTED]"
        return sanitized
