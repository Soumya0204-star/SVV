"""Evidence extraction helpers for recommendation prioritization."""

from typing import List

from src.models import ClassificationResult


class EvidenceExtractor:
    """Utility to normalize and prioritize evidence lines."""

    def top_evidence(self, classification: ClassificationResult, limit: int = 5) -> List[str]:
        """Return de-duplicated evidence lines preserving order."""
        seen = set()
        selected: List[str] = []
        for line in classification.evidence:
            if line in seen:
                continue
            seen.add(line)
            selected.append(line)
            if len(selected) >= limit:
                break
        return selected
