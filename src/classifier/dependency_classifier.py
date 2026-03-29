"""Classifier for dependency readiness and startup ordering issues."""

from src.classifier.base_classifier import BaseClassifier, compile_patterns


class DependencyClassifier(BaseClassifier):
    """Detect failures caused by unready dependencies."""

    category = "dependency_readiness_issue"
    pattern_map = {
        "database_not_ready": compile_patterns(
            [
                r"ready for connections",
                r"mysql is starting",
                r"database system is starting up",
            ]
        ),
        "service_timeout": compile_patterns(
            [
                r"timeout",
                r"timed out",
            ]
        ),
        "health_check_failures": compile_patterns(
            [
                r"health check failed",
                r"unhealthy",
            ]
        ),
        "migration_missing": compile_patterns(
            [
                r"no such table",
                r"relation does not exist",
            ]
        ),
    }
    subtype_weights = {
        "database_not_ready": 1.3,
        "service_timeout": 1.1,
        "health_check_failures": 1.2,
        "migration_missing": 1.4,
    }
    negative_pattern_map = {
        "database_not_ready": compile_patterns(
            [
                r"database system is ready to accept connections",
            ]
        ),
    }
