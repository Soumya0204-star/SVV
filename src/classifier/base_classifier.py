"""Base utilities for rule-based triage classifiers."""

from abc import ABC
import re
from typing import Dict, List, Optional, Pattern, Set

from src.models import ClassificationResult


class BaseClassifier(ABC):
    """Base rule-driven classifier that scans log lines with regex patterns."""

    category: str = "unknown"
    # Mapping of subtype -> list of regex patterns.
    pattern_map: Dict[str, List[Pattern[str]]] = {}
    # Optional subtype weights to prioritize stronger signals.
    subtype_weights: Dict[str, float] = {}
    # Optional negative patterns to suppress known false positives.
    negative_pattern_map: Dict[str, List[Pattern[str]]] = {}

    def classify(
        self,
        logs_by_container: Dict[str, List[str]],
        context: Optional[Dict[str, object]] = None,
    ) -> Optional[ClassificationResult]:
        """Return classification result with confidence, evidence, and impacted containers."""
        context = context or {}
        evidence_lines: List[str] = []
        affected_containers: Set[str] = set()
        matched_patterns: Dict[str, List[str]] = {}

        subtype_hits = 0
        total_matches = 0
        weighted_matches = 0.0

        for subtype, patterns in self.pattern_map.items():
            subtype_evidence: List[str] = []
            negative_patterns = self.negative_pattern_map.get(subtype, [])
            subtype_weight = self.subtype_weights.get(subtype, 1.0)
            for container, lines in logs_by_container.items():
                for line in lines:
                    if self._line_matches_any(line, negative_patterns):
                        continue
                    if self._line_matches_any(line, patterns):
                        total_matches += 1
                        weighted_matches += subtype_weight
                        affected_containers.add(container)
                        formatted = f"[{container}] {line}"
                        subtype_evidence.append(formatted)
                        evidence_lines.append(formatted)
            if subtype_evidence:
                subtype_hits += 1
                matched_patterns[subtype] = subtype_evidence[:10]

        extra = self._augment_with_context(context)
        if extra:
            total_matches += extra["additional_matches"]
            weighted_matches += float(extra.get("additional_matches", 0))
            evidence_lines.extend(extra["evidence_lines"])
            affected_containers.update(extra["affected_containers"])
            matched_patterns.update(extra["matched_patterns"])
            subtype_hits += extra["subtype_hits"]

        if total_matches == 0:
            return None

        confidence = self._compute_confidence(
            subtype_hits=subtype_hits,
            total_matches=total_matches,
            weighted_matches=weighted_matches,
            affected_containers=affected_containers,
            context=context,
        )
        return ClassificationResult(
            category=self.category,
            confidence=confidence,
            affected_containers=sorted(affected_containers),
            evidence=evidence_lines[:20],
            matched_patterns=matched_patterns,
        )

    def _augment_with_context(self, context: Dict[str, object]) -> Optional[Dict[str, object]]:
        """Allow subclasses to inject additional non-log signals."""
        return None

    def _compute_confidence(
        self,
        subtype_hits: int,
        total_matches: int,
        weighted_matches: float,
        affected_containers: Set[str],
        context: Dict[str, object],
    ) -> float:
        """Compute confidence in range [0, 1] using patterns and runtime state."""
        total_subtypes = max(1, len(self.pattern_map))
        subtype_ratio = subtype_hits / total_subtypes
        count_ratio = min(1.0, weighted_matches / 10.0)

        container_states = context.get("container_states", {})
        impacted_states = [container_states.get(name, {}) for name in affected_containers]
        failed_impacted = [
            state
            for state in impacted_states
            if int(state.get("exit_code", 0) or 0) != 0
            or str(state.get("status", "")).lower() in {"exited", "dead", "restarting"}
        ]
        restart_score = min(
            1.0,
            sum(int(state.get("restart_count", 0) or 0) for state in impacted_states) / 5.0,
        )
        failure_score = (len(failed_impacted) / len(impacted_states)) if impacted_states else 0.0

        confidence = (
            0.35
            + (0.45 * subtype_ratio)
            + (0.2 * count_ratio)
            + (0.05 * failure_score)
            + (0.03 * restart_score)
        )
        return round(min(1.0, confidence), 2)

    def _line_matches_any(self, line: str, patterns: List[Pattern[str]]) -> bool:
        """Return true if line matches any supplied regex pattern."""
        return any(pattern.search(line) is not None for pattern in patterns)


def compile_patterns(raw_patterns: List[str]) -> List[Pattern[str]]:
    """Compile case-insensitive patterns once for classifier reuse."""
    return [re.compile(pattern, re.IGNORECASE) for pattern in raw_patterns]
