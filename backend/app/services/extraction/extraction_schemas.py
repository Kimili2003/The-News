from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import ClaimStatus, ClaimType, SupportType


class StrictExtractionModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SourceContext(StrictExtractionModel):
    rawItemId: str
    sourceId: str
    sourceName: str | None = None
    sourceType: str
    canConfirmFacts: bool
    canGenerateSignals: bool
    requiresCorroboration: bool
    confirmationScope: str | None = None
    maxClaimStatusAllowed: str | None = None
    eventId: str | None = None


class EntityCandidate(StrictExtractionModel):
    name: str = Field(min_length=1)
    entityType: Literal[
        "person",
        "company",
        "country",
        "government",
        "university",
        "lab",
        "technology",
        "product",
        "paper",
        "policy",
        "organization",
        "model",
        "dataset",
        "repo",
    ]
    aliases: list[str] = Field(default_factory=list)
    evidenceSpan: str = Field(min_length=1)
    confidence: float = Field(ge=0.0, le=1.0)
    role: str | None = None


class EntityExtractionResult(StrictExtractionModel):
    entities: list[EntityCandidate] = Field(default_factory=list)


class ClaimCandidate(StrictExtractionModel):
    text: str = Field(min_length=1)
    claimType: ClaimType
    status: ClaimStatus = ClaimStatus.unverified
    evidenceSpan: str | None = None
    entities: list[str] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    sourceGrounded: bool = True
    confidence: float = Field(ge=0.0, le=1.0)
    uncertainty: str | None = None
    domain: str | None = None
    subject: str | None = None
    entityNames: list[str] = Field(default_factory=list)


class ClaimExtractionResult(StrictExtractionModel):
    claims: list[ClaimCandidate] = Field(default_factory=list)


class EvidenceSpanCandidate(StrictExtractionModel):
    claimText: str = Field(min_length=1)
    evidenceSpan: str = Field(min_length=1)


class EvidenceSpanExtractionResult(StrictExtractionModel):
    spans: list[EvidenceSpanCandidate] = Field(default_factory=list)


class EvidenceClassificationItem(StrictExtractionModel):
    claimText: str = Field(min_length=1)
    evidenceSpan: str = Field(min_length=1)
    supportType: SupportType
    directness: Literal["direct", "indirect", "weak", "none"]
    explanation: str = Field(min_length=1)
    confidence: float = Field(ge=0.0, le=1.0)


class EvidenceClassificationResult(StrictExtractionModel):
    items: list[EvidenceClassificationItem] = Field(default_factory=list)


class ContradictionCandidate(StrictExtractionModel):
    claimA: str = Field(min_length=1)
    claimB: str = Field(min_length=1)
    evidenceA: str = Field(min_length=1)
    evidenceB: str = Field(min_length=1)
    contradictionType: Literal["direct", "partial", "source_conflict", "unclear"]
    explanation: str = Field(min_length=1)
    confidence: float = Field(ge=0.0, le=1.0)


class ContradictionDetectionResult(StrictExtractionModel):
    contradictions: list[ContradictionCandidate] = Field(default_factory=list)
