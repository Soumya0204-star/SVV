"""Generate troubleshooting recommendations from classifications."""

from typing import Dict, List

from src.models import ClassificationResult
from src.recommender.evidence_extractor import EvidenceExtractor


class SuggestionEngine:
    """Map failure patterns to actionable remediation steps."""

    def __init__(self) -> None:
        """Initialize evidence helper."""
        self.evidence_extractor = EvidenceExtractor()

    def generate(
        self,
        classifications: List[ClassificationResult],
        context: Dict[str, object],
    ) -> List[str]:
        """Return prioritized recommendation list."""
        recommendations: List[str] = []

        missing_env = context.get("missing_env_vars", [])
        collector_errors = [str(item) for item in context.get("collector_errors", [])]

        for result in sorted(classifications, key=lambda item: item.confidence, reverse=True):
            if result.category == "configuration_error":
                recommendations.extend(self._config_suggestions(result, missing_env))
            if result.category == "network_error":
                recommendations.extend(self._network_suggestions(result))
            if result.category == "dependency_readiness_issue":
                recommendations.extend(self._dependency_suggestions(result))

        if any("docker daemon unavailable" in line.lower() for line in collector_errors):
            recommendations.append(
                "Docker daemon is unavailable: start Docker Desktop/Engine and verify with 'docker version'"
            )

        if any("compose file not found" in line.lower() for line in collector_errors):
            recommendations.append(
                "Compose file missing: run with '-f compose.yaml' or place a compose file in the project root"
            )

        return self._deduplicate(recommendations)

    def _config_suggestions(
        self,
        result: ClassificationResult,
        missing_env: List[str],
    ) -> List[str]:
        """Generate suggestions for config failures."""
        suggestions: List[str] = []
        patterns = result.matched_patterns

        if "missing_environment_variables" in patterns or missing_env:
            values = ", ".join(missing_env) if missing_env else "<inspect logs for variable names>"
            suggestions.append(f"Add missing environment variables: {values}")

        if "port_conflicts" in patterns:
            suggestions.append(
                "Change ports or stop conflicting service: inspect host process using the occupied port"
            )

        if "invalid_volume_mounts" in patterns:
            suggestions.append("Check directory permissions and existence for all host volume mounts")

        if "yaml_syntax_errors" in patterns:
            suggestions.append("Validate docker-compose.yml syntax and service keys")

        if not suggestions:
            suggestions.append("Review Docker Compose service definitions for configuration mismatches")

        return suggestions

    def _network_suggestions(self, result: ClassificationResult) -> List[str]:
        """Generate suggestions for network failures."""
        suggestions: List[str] = []
        patterns = result.matched_patterns

        if "dns_resolution_failures" in patterns:
            suggestions.append("Check network connectivity and DNS configuration")

        if "connection_refused" in patterns:
            suggestions.append("Verify service is running and port is exposed")

        if "host_not_found" in patterns:
            suggestions.append("Verify referenced service names match docker-compose service names")

        if "network_not_created" in patterns:
            suggestions.append("Create network: docker network create <name>")

        if not suggestions:
            suggestions.append("Inspect Docker network attachments and service discovery configuration")

        return suggestions

    def _dependency_suggestions(self, result: ClassificationResult) -> List[str]:
        """Generate suggestions for dependency readiness issues."""
        suggestions: List[str] = []
        patterns = result.matched_patterns

        if "database_not_ready" in patterns:
            suggestions.append("Add healthcheck and depends_on condition")

        if "migration_missing" in patterns:
            suggestions.append("Run migrations: python manage.py migrate")

        if "service_timeout" in patterns:
            suggestions.append("Increase timeout or check service startup time")

        if "health_check_failures" in patterns:
            suggestions.append("Review health check command, interval, and retries")

        if not suggestions:
            suggestions.append("Align startup order to ensure dependencies are ready before app boot")

        return suggestions

    def _deduplicate(self, items: List[str]) -> List[str]:
        """Remove duplicate suggestions while preserving order."""
        seen = set()
        output: List[str] = []
        for item in items:
            if item in seen:
                continue
            seen.add(item)
            output.append(item)
        return output
