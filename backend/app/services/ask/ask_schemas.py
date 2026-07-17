from datetime import datetime
from enum import StrEnum
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.enums import ClaimStatus, ClaimType, EvidenceLevel, SourceType


class AskQueryType(StrEnum):
    claim_support_check = "claim_support_check"
    contradiction_check = "contradiction_check"
    source_comparison = "source_comparison"
    related_event_lookup = "related_event_lookup"
    entity_event_history = "entity_event_history"
    evidence_gap_explanation = "evidence_gap_explanation"
    community_signal_trace = "community_signal_trace"
    event_summary_with_evidence = "event_summary_with_evidence"
    confidence_explanation = "confidence_explanation"
    signal_explanation = "signal_explanation"
    unsupported_prediction = "unsupported_prediction"
    financial_advice = "financial_advice"
    medical_advice = "medical_advice"
    legal_conclusion = "legal_conclusion"
    personal_judgment = "personal_judgment"
    unsupported_fact_claim = "unsupported_fact_claim"
    raw_speculation = "raw_speculation"


SUPPORTED_QUERY_TYPES = {
    AskQueryType.claim_support_check,
    AskQueryType.contradiction_check,
    AskQueryType.source_comparison,
    AskQueryType.related_event_lookup,
    AskQueryType.entity_event_history,
    AskQueryType.evidence_gap_explanation,
    AskQueryType.community_signal_trace,
    AskQueryType.event_summary_with_evidence,
    AskQueryType.confidence_explanation,
    AskQueryType.signal_explanation,
}


class DirectAnswerMode(StrEnum):
    supported = "supported"
    disputed = "disputed"
    insufficient_evidence = "insufficient_evidence"
    signal_only = "signal_only"
    mixed = "mixed"
    unsupported = "unsupported"


class EvidenceUsageType(StrEnum):
    supporting = "supporting"
    contradicting = "contradicting"
    mentions_only = "mentions_only"
    context = "context"
    evidence_gap = "evidence_gap"
    source_limitation = "source_limitation"


class AskFilters(BaseModel):
    model_config = ConfigDict(extra="forbid")

    sourceTypes: list[SourceType] = Field(default_factory=list)
    evidenceLevels: list[EvidenceLevel] = Field(default_factory=list)
    claimStatus: list[ClaimStatus] = Field(default_factory=list)
    claimTypes: list[ClaimType] = Field(default_factory=list)
    entity: str | None = None
    eventId: UUID | None = None
    claimId: UUID | None = None
    sourceId: UUID | None = None
    watchlistId: UUID | None = None
    dateFrom: datetime | None = None
    dateTo: datetime | None = None
    minConfidence: float | None = Field(default=None, ge=0, le=100)
    minSignal: float | None = Field(default=None, ge=0, le=100)
    includeCommunitySignals: bool = True
    includeDisputed: bool = True
    requirePrimaryEvidence: bool = False
    requireIndependentSources: bool = False

    @field_validator("entity")
    @classmethod
    def clean_entity(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        return value or None


class AskRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: str = Field(min_length=3, max_length=1000)
    watchlistId: UUID | None = None
    filters: AskFilters = Field(default_factory=AskFilters)


class ClassifiedQuestion(BaseModel):
    queryType: AskQueryType
    supported: bool
    reason: str


class Citation(BaseModel):
    evidenceId: UUID
    claimId: UUID
    sourceId: UUID
    sourceName: str
    supportType: str
    quote: str | None = None
    url: str | None = None
    validationNotes: list[str] = Field(default_factory=list)


class AskAnswer(BaseModel):
    answer: str
    directAnswer: DirectAnswerMode
    confidenceScore: float
    confidenceBand: str
    signalScore: float
    signalBand: str
    claims: list[dict] = Field(default_factory=list)
    supportingEvidence: list[dict] = Field(default_factory=list)
    contradictingEvidence: list[dict] = Field(default_factory=list)
    evidenceGaps: list[dict] = Field(default_factory=list)
    sourceLimitations: list[str] = Field(default_factory=list)
    uncertainties: list[str] = Field(default_factory=list)
    citations: list[Citation] = Field(default_factory=list)
    graphTraceId: UUID | None = None
    retrievalTraceId: UUID | None = None


class AskRunItem(BaseModel):
    id: UUID
    question: str
    queryType: str
    status: str
    startedAt: datetime
    finishedAt: datetime | None
    directAnswerMode: str | None
    confidenceScore: float
    signalScore: float
    graphTraceId: UUID | None
    retrievalTraceId: UUID | None
    errorMessage: str | None
    metadata: dict | None
    createdAt: datetime


class AskRunEvidenceItem(BaseModel):
    id: UUID
    askRunId: UUID
    evidenceId: UUID | None
    claimId: UUID | None
    sourceId: UUID | None
    usageType: str
    citationValid: bool
    validationNotes: str | None
    createdAt: datetime


class AskRunsListResponse(BaseModel):
    items: list[AskRunItem]
    limit: int
    offset: int
    total: int


class AskRunResponse(BaseModel):
    askRun: AskRunItem


class AskRunEvidenceResponse(BaseModel):
    items: list[AskRunEvidenceItem]
