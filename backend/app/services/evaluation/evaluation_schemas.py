from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import (
    EvaluationEvaluatorType,
    EvaluationSampleStatus,
    EvaluationSampleType,
    EvaluationTargetType,
    DataOrigin,
    PipelineRunStatus,
    QAFindingCategory,
    QAFindingSeverity,
    QAFindingStatus,
)


class EvaluationModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class EvaluationRunRequest(EvaluationModel):
    runType: str = "full"
    sampleLimit: int = Field(default=20, ge=0, le=200)


class SampleGenerateRequest(EvaluationModel):
    sampleTypes: list[EvaluationSampleType] = Field(default_factory=list)
    limit: int = Field(default=20, ge=1, le=200)
    dataOrigin: DataOrigin | None = None
    realOnly: bool | None = None


class EvaluationSamplePatchRequest(EvaluationModel):
    model_config = ConfigDict(extra="forbid")

    status: EvaluationSampleStatus | None = None
    assignedTo: str | None = None
    metadata: dict | None = None


class EvaluationReviewRequest(EvaluationModel):
    status: EvaluationSampleStatus = EvaluationSampleStatus.reviewed
    metricName: str = "manual_review"
    score: float = Field(default=1, ge=0, le=1)
    passed: bool = True
    notes: str | None = None
    metadata: dict | None = None


class QAFindingPatchRequest(EvaluationModel):
    model_config = ConfigDict(extra="forbid")

    status: QAFindingStatus | None = None
    resolutionNotes: str | None = None


class EvaluationSampleItem(EvaluationModel):
    id: UUID
    sampleType: EvaluationSampleType
    targetType: EvaluationTargetType
    targetId: UUID
    sourceId: UUID | None
    eventId: UUID | None
    claimId: UUID | None
    evidenceId: UUID | None
    askRunId: UUID | None
    graphTraceId: UUID | None
    status: EvaluationSampleStatus
    assignedTo: str | None
    createdAt: datetime
    reviewedAt: datetime | None
    metadata: dict | None


class EvaluationResultItem(EvaluationModel):
    id: UUID
    sampleId: UUID
    metricName: str
    score: float
    passed: bool
    evaluatorType: EvaluationEvaluatorType
    notes: str | None
    createdAt: datetime
    metadata: dict | None


class EvaluationRunItem(EvaluationModel):
    id: UUID
    runType: str
    status: PipelineRunStatus
    startedAt: datetime
    finishedAt: datetime | None
    samplesCreated: int
    samplesEvaluated: int
    passCount: int
    failCount: int
    errorMessage: str | None
    metadata: dict | None


class QAFindingItem(EvaluationModel):
    id: UUID
    severity: QAFindingSeverity
    category: QAFindingCategory
    title: str
    description: str
    affectedFile: str | None
    affectedObjectType: str | None
    affectedObjectId: UUID | None
    status: QAFindingStatus
    createdAt: datetime
    resolvedAt: datetime | None
    resolutionNotes: str | None


class EvaluationSampleListResponse(EvaluationModel):
    items: list[EvaluationSampleItem]
    limit: int
    offset: int
    total: int


class EvaluationSampleResponse(EvaluationModel):
    sample: EvaluationSampleItem


class EvaluationResultListResponse(EvaluationModel):
    items: list[EvaluationResultItem]
    limit: int
    offset: int
    total: int


class EvaluationResultResponse(EvaluationModel):
    result: EvaluationResultItem


class EvaluationRunListResponse(EvaluationModel):
    items: list[EvaluationRunItem]
    limit: int
    offset: int
    total: int


class EvaluationRunResponse(EvaluationModel):
    evaluationRun: EvaluationRunItem


class QAFindingListResponse(EvaluationModel):
    items: list[QAFindingItem]
    limit: int
    offset: int
    total: int


class QAFindingResponse(EvaluationModel):
    finding: QAFindingItem


class EvaluationMetricsResponse(EvaluationModel):
    metrics: list[dict]


class EvaluationMetricsSummaryResponse(EvaluationModel):
    summary: dict


class SampleGenerationResponse(EvaluationModel):
    items: list[EvaluationSampleItem]
    explanation: str


class RealDataTrialRequest(EvaluationModel):
    sourceIds: list[UUID] = Field(default_factory=list)
    sampleLimit: int = Field(default=20, ge=0, le=200)
    metadata: dict | None = None


class RealDataTrialItem(EvaluationModel):
    id: UUID
    status: PipelineRunStatus
    startedAt: datetime
    finishedAt: datetime | None
    sourceCount: int
    rawItemsInserted: int
    duplicateRate: float
    extractionSampleCount: int
    claimSupportAccuracy: float
    citationCorrectness: float
    unsupportedInferenceRate: float
    communitySignalAsFactCount: int
    fakeGraphPathCount: int
    askAiUnsupportedAnswerCount: int
    criticalFindingsCount: int
    metadata: dict | None
    createdAt: datetime


class RealDataTrialResponse(EvaluationModel):
    trial: RealDataTrialItem


class RealDataTrialListResponse(EvaluationModel):
    items: list[RealDataTrialItem]
    limit: int
    offset: int
    total: int


ALL_METRICS = [
    "event_clustering_accuracy",
    "duplicate_event_rate",
    "false_merge_rate",
    "related_event_precision",
    "claim_extraction_precision",
    "claim_grounding_rate",
    "unsupported_claim_rate",
    "community_signal_misclassification_rate",
    "opinion_as_fact_rate",
    "prediction_as_confirmed_rate",
    "claim_support_accuracy",
    "evidence_span_correctness",
    "support_type_accuracy",
    "mentions_as_support_rate",
    "context_as_support_rate",
    "secondary_as_primary_rate",
    "citation_correctness",
    "citation_supports_answer_claim",
    "citation_in_retrieved_path",
    "invalid_citation_rate",
    "hallucination_rate",
    "insufficient_evidence_correctness",
    "uncertainty_visibility_rate",
    "contradiction_visibility_rate",
    "evidence_gap_visibility_rate",
    "unsupported_answer_rate",
    "confidence_calibration",
    "signal_confidence_separation",
    "high_signal_low_confidence_correctness",
    "community_only_high_confidence_rate",
    "evidence_gap_penalty_correctness",
    "graph_path_validity",
    "evidence_path_completeness",
    "graph_trace_completeness",
    "fake_graph_path_rate",
    "raw_article_only_graph_usage_rate",
    "source_policy_compliance",
    "community_source_fact_confirmation_violation_rate",
    "source_independence_count_accuracy",
    "prohibited_source_ingestion_rate",
]


MVP_THRESHOLDS = {
    "event_clustering_accuracy": ">80%",
    "claim_support_accuracy": ">85%",
    "citation_correctness": ">85%",
    "unsupported_inference_rate": "<10%",
    "duplicate_event_rate": "<15%",
    "weak_signal_overstatement_critical_cases": "0",
    "community_signal_as_fact_critical_cases": "0",
    "ask_ai_unsupported_answer_critical_cases": "0",
    "fake_graph_path_critical_cases": "0",
}
