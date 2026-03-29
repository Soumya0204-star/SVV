"""Classifier for Docker Compose configuration failures."""

from typing import Dict, List, Optional

from src.classifier.base_classifier import BaseClassifier, compile_patterns


class ConfigClassifier(BaseClassifier):
    """Detect configuration-related failures from logs and config context."""

    category = "configuration_error"
    pattern_map = {
        "missing_environment_variables": compile_patterns(
            [
                r"requires environment variable",
                r"\$\{.*\}\s+not\s+set",
                r"environment variable .* not set",
            ]
        ),
        "port_conflicts": compile_patterns(
            [
                r"port is already allocated",
                r"address already in use",
            ]
        ),
        "invalid_volume_mounts": compile_patterns(
            [
                r"no such file or directory",
                r"mount .* does not exist",
            ]
        ),
        "yaml_syntax_errors": compile_patterns(
            [
                r"yaml:",
                r"invalid config",
                r"did not find expected",
            ]
        ),
    }
    subtype_weights = {
        "missing_environment_variables": 1.4,
        "port_conflicts": 1.2,
        "invalid_volume_mounts": 1.1,
        "yaml_syntax_errors": 1.5,
    }
    negative_pattern_map = {
        "invalid_volume_mounts": compile_patterns(
            [
                r"(watch|reload) file not found",
            ]
        ),
    }

    def _augment_with_context(self, context: Dict[str, object]) -> Optional[Dict[str, object]]:
        """Use compose parsing metadata to strengthen config classification."""
        missing_vars = context.get("missing_env_vars", [])
        collector_errors = context.get("collector_errors", [])

        evidence_lines: List[str] = []
        matched_patterns: Dict[str, List[str]] = {}
        additional_matches = 0
        subtype_hits = 0

        if missing_vars:
            additional_matches += len(missing_vars)
            subtype_hits += 1
            line = f"Missing required environment variables: {', '.join(missing_vars)}"
            evidence_lines.append(line)
            matched_patterns["missing_environment_variables"] = [line]

        yaml_errors = [err for err in collector_errors if "yaml" in err.lower() or "compose" in err.lower()]
        if yaml_errors:
            additional_matches += len(yaml_errors)
            subtype_hits += 1
            matched_patterns["yaml_syntax_errors"] = yaml_errors
            evidence_lines.extend(yaml_errors)

        if additional_matches == 0:
            return None

        return {
            "additional_matches": additional_matches,
            "evidence_lines": evidence_lines,
            "affected_containers": set(),
            "matched_patterns": matched_patterns,
            "subtype_hits": subtype_hits,
        }
