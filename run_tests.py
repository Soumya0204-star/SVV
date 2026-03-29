"""Scenario test runner for Docker Compose Failure Triage Assistant."""

import json
import tempfile
from pathlib import Path
import sys
from typing import Dict, List

from src.classifier.config_classifier import ConfigClassifier
from src.classifier.dependency_classifier import DependencyClassifier
from src.classifier.network_classifier import NetworkClassifier
from src.orchestrator import TriageOrchestrator
from src.recommender.suggestion_engine import SuggestionEngine


def assert_true(condition: bool, message: str) -> None:
    """Raise assertion error with custom message."""
    if not condition:
        raise AssertionError(message)


def run_config_error_scenario() -> Dict[str, object]:
    """Validate detection of missing environment variable configuration issue."""
    classifier = ConfigClassifier()
    engine = SuggestionEngine()

    logs: Dict[str, List[str]] = {
        "web": [
            "service web requires environment variable REQUIRED_API_KEY",
            "failed to deploy stack",
        ]
    }
    context = {
        "missing_env_vars": ["REQUIRED_API_KEY"],
        "collector_errors": [],
    }

    result = classifier.classify(logs, context)
    assert_true(result is not None, "Config classifier did not produce a result")
    assert_true(result.category == "configuration_error", "Unexpected category for config scenario")
    assert_true(result.confidence > 0.5, "Config scenario confidence too low")

    suggestions = engine.generate([result], context)
    assert_true(
        any("Add missing environment variables" in item for item in suggestions),
        "Expected missing env var recommendation",
    )

    return {
        "scenario": "config_error",
        "classification": result.category,
        "confidence": result.confidence,
        "recommendations": suggestions,
    }


def run_network_error_scenario() -> Dict[str, object]:
    """Validate detection of network resolution and connection errors."""
    classifier = NetworkClassifier()
    engine = SuggestionEngine()

    logs: Dict[str, List[str]] = {
        "app": [
            "temporary failure in name resolution",
            "connection refused while dialing target",
        ]
    }

    result = classifier.classify(logs, {})
    assert_true(result is not None, "Network classifier did not produce a result")
    assert_true(result.category == "network_error", "Unexpected category for network scenario")
    assert_true(result.confidence > 0.4, "Network scenario confidence too low")

    suggestions = engine.generate([result], {})
    assert_true(
        any("DNS" in item or "service" in item for item in suggestions),
        "Expected network troubleshooting recommendation",
    )

    return {
        "scenario": "network_error",
        "classification": result.category,
        "confidence": result.confidence,
        "recommendations": suggestions,
    }


def run_dependency_error_scenario() -> Dict[str, object]:
    """Validate detection of dependency readiness startup issue."""
    classifier = DependencyClassifier()
    engine = SuggestionEngine()

    logs: Dict[str, List[str]] = {
        "app": [
            "database system is starting up",
            "health check failed",
            "request timed out while waiting for database",
        ]
    }

    result = classifier.classify(logs, {})
    assert_true(result is not None, "Dependency classifier did not produce a result")
    assert_true(
        result.category == "dependency_readiness_issue",
        "Unexpected category for dependency scenario",
    )
    assert_true(result.confidence > 0.5, "Dependency scenario confidence too low")

    suggestions = engine.generate([result], {})
    assert_true(
        any("healthcheck" in item.lower() or "timeout" in item.lower() for item in suggestions),
        "Expected dependency readiness recommendation",
    )

    return {
        "scenario": "dependency_error",
        "classification": result.category,
        "confidence": result.confidence,
        "recommendations": suggestions,
    }


class _MockContainer:
    def __init__(self) -> None:
        self.name = "web"
        self.status = "exited"
        self.attrs = {
            "State": {"Status": "exited", "ExitCode": 1},
            "RestartCount": 3,
        }

    def logs(self, tail: int = 100, timestamps: bool = False) -> bytes:
        del tail, timestamps
        lines = [
            "service web requires environment variable API_KEY",
            "address already in use",
        ]
        return "\n".join(lines).encode("utf-8")

    def stats(self, stream: bool = False) -> Dict[str, object]:
        del stream
        return {
            "cpu_stats": {
                "cpu_usage": {"total_usage": 2000000, "percpu_usage": [1, 1]},
                "system_cpu_usage": 4000000,
                "online_cpus": 2,
            },
            "precpu_stats": {
                "cpu_usage": {"total_usage": 1000000},
                "system_cpu_usage": 2000000,
            },
            "memory_stats": {
                "usage": 1024 * 1024 * 64,
                "limit": 1024 * 1024 * 256,
            },
        }


class _MockContainerManager:
    def __init__(self) -> None:
        self._items = [_MockContainer()]

    def list(self, all: bool = True):
        del all
        return self._items


class _MockDockerClient:
    def __init__(self) -> None:
        self.containers = _MockContainerManager()

    def ping(self) -> None:
        return None


class _TestOrchestrator(TriageOrchestrator):
    def __init__(self, compose_file: str) -> None:
        self._mock_client = _MockDockerClient()
        super().__init__(compose_file=compose_file)

    def _create_docker_client(self):
        return self._mock_client


def run_mock_integration_scenario() -> Dict[str, object]:
    """Validate orchestrator end-to-end using mocked Docker API responses."""
    with tempfile.TemporaryDirectory() as temp_dir:
        compose_path = Path(temp_dir) / "compose.yaml"
        compose_path.write_text(
            """
services:
  web:
    image: nginx
    environment:
      - API_KEY=${API_KEY}
""".strip(),
            encoding="utf-8",
        )

        orchestrator = _TestOrchestrator(compose_file=str(compose_path))
        report = orchestrator.run()
        payload = report.to_dict()

        assert_true(payload["summary"]["total_containers"] == 1, "Expected one mocked container")
        assert_true(
            payload["summary"]["failed_containers"] == 1,
            "Expected one failed mocked container",
        )

        categories = [item["category"] for item in payload["classifications"]]
        assert_true("configuration_error" in categories, "Expected config classification in integration test")

        config_result = next(
            item
            for item in payload["classifications"]
            if item["category"] == "configuration_error"
        )
        assert_true(
            config_result["confidence"] >= 0.6,
            "Expected stronger confidence from weighted/runtime signals",
        )

        recommendations = payload["recommendations"]
        assert_true(
            any("Add missing environment variables" in item for item in recommendations),
            "Expected env var recommendation in integration test",
        )

        return {
            "scenario": "mock_integration",
            "expected_classification": "configuration_error",
            "classification": config_result["category"],
            "confidence": config_result["confidence"],
            "recommendations": recommendations,
        }


def evaluate_classification_metrics(results: List[Dict[str, object]]) -> Dict[str, float]:
    """Compute simple accuracy, macro precision, and macro recall from labeled scenarios."""
    expected_pairs = [
        ("config_error", "configuration_error"),
        ("network_error", "network_error"),
        ("dependency_error", "dependency_readiness_issue"),
        ("mock_integration", "configuration_error"),
    ]
    expected_by_scenario = {name: label for name, label in expected_pairs}

    labels = sorted(set(expected_by_scenario.values()))
    true_positive = {label: 0 for label in labels}
    false_positive = {label: 0 for label in labels}
    false_negative = {label: 0 for label in labels}

    correct = 0
    total = 0
    for result in results:
        scenario = str(result.get("scenario", ""))
        predicted = str(result.get("classification", ""))
        expected = expected_by_scenario.get(scenario)
        if not expected:
            continue

        total += 1
        if predicted == expected:
            correct += 1
            true_positive[expected] += 1
        else:
            false_positive[predicted] = false_positive.get(predicted, 0) + 1
            false_negative[expected] += 1

    precision_values: List[float] = []
    recall_values: List[float] = []
    for label in labels:
        tp = true_positive.get(label, 0)
        fp = false_positive.get(label, 0)
        fn = false_negative.get(label, 0)

        precision = tp / (tp + fp) if (tp + fp) else 0.0
        recall = tp / (tp + fn) if (tp + fn) else 0.0
        precision_values.append(precision)
        recall_values.append(recall)

    accuracy = (correct / total) if total else 0.0
    macro_precision = sum(precision_values) / len(precision_values) if precision_values else 0.0
    macro_recall = sum(recall_values) / len(recall_values) if recall_values else 0.0

    return {
        "accuracy": round(accuracy, 3),
        "macro_precision": round(macro_precision, 3),
        "macro_recall": round(macro_recall, 3),
        "samples": float(total),
    }


def main() -> int:
    """Run all required scenarios and print structured results."""
    results = [
        run_config_error_scenario(),
        run_network_error_scenario(),
        run_dependency_error_scenario(),
        run_mock_integration_scenario(),
    ]
    metrics = evaluate_classification_metrics(results)
    print("All scenario tests passed.")
    print(json.dumps(results, indent=2))
    print("Evaluation metrics:")
    print(json.dumps(metrics, indent=2))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except AssertionError as exc:
        print(f"Test failed: {exc}")
        sys.exit(1)
