from dataclasses import dataclass, field
from uuid import UUID

from app.models.enums import ClaimStatus, EventStatus


CONFIDENCE_COMPONENTS = (
    "primarySourceScore",
    "independentSourceScore",
    "sourceReliabilityScore",
    "evidenceDirectnessScore",
    "recencyScore",
    "contradictionPenalty",
    "evidenceGapPenalty",
)

SIGNAL_COMPONENTS = (
    "communityVolume",
    "growthRate",
    "entityImportance",
    "crossPlatformPresence",
    "noveltyScore",
    "credibilityHint",
)


@dataclass(slots=True)
class ConfidenceResult:
    score: float
    band: str
    components: dict[str, float]
    reasons: list[str] = field(default_factory=list)
    limitations: list[str] = field(default_factory=list)
    evidence_gaps: list[dict] = field(default_factory=list)
    support_count: int = 0
    contradiction_count: int = 0
    independent_source_count: int = 0
    has_policy_valid_primary: bool = False
    has_major_contradiction: bool = False
    only_mentions_or_context: bool = False
    only_secondary_reports: bool = False
    community_only: bool = False
    has_open_blocking_gap: bool = False


@dataclass(slots=True)
class SignalResult:
    score: float
    band: str
    components: dict[str, float]
    reasons: list[str] = field(default_factory=list)
    limitations: list[str] = field(default_factory=list)


@dataclass(slots=True)
class DisputeResult:
    status: ClaimStatus
    reasons: list[str] = field(default_factory=list)
    limitations: list[str] = field(default_factory=list)


@dataclass(slots=True)
class ClaimScoreResult:
    claim_id: UUID
    confidence: ConfidenceResult
    signal: SignalResult
    dispute: DisputeResult
    status: ClaimStatus


@dataclass(slots=True)
class EventScoreResult:
    event_id: UUID
    confidence_score: float
    confidence_band: str
    signal_score: float
    signal_band: str
    status: EventStatus
    importance_score: float
    components: dict[str, float]
    reasons: list[str]
    limitations: list[str]
    evidence_gaps: list[dict]


def clamp(value: float, minimum: float = 0, maximum: float = 100) -> float:
    return max(minimum, min(maximum, round(value, 2)))


def score_band(score: float) -> str:
    if score >= 85:
        return "high"
    if score >= 65:
        return "medium_high"
    if score >= 45:
        return "medium"
    if score >= 25:
        return "low"
    return "very_low"
