"""Typed models for triage data flow."""

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Dict, List, Optional


@dataclass
class ContainerInfo:
    """Runtime state and metrics for a Docker container."""

    name: str
    status: str
    exit_code: int
    restart_count: int = 0
    cpu_percent: Optional[float] = None
    memory_usage: Optional[str] = None
    memory_percent: Optional[float] = None


@dataclass
class ClassificationResult:
    """Classification output for one failure category."""

    category: str
    confidence: float
    affected_containers: List[str] = field(default_factory=list)
    evidence: List[str] = field(default_factory=list)
    matched_patterns: Dict[str, List[str]] = field(default_factory=dict)


@dataclass
class TriageReport:
    """Final report payload returned by orchestrator."""

    containers: List[ContainerInfo]
    classifications: List[ClassificationResult]
    recommendations: List[str]
    summary: Dict[str, object]
    metadata: Dict[str, object] = field(default_factory=dict)
    timestamp: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )

    def to_dict(self) -> Dict[str, object]:
        """Serialize report to a JSON-compatible dictionary."""
        return {
            "timestamp": self.timestamp,
            "containers": [asdict(item) for item in self.containers],
            "classifications": [asdict(item) for item in self.classifications],
            "recommendations": self.recommendations,
            "summary": self.summary,
            "metadata": self.metadata,
        }
