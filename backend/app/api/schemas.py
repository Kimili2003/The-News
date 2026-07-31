from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import (
    ClaimStatus,
    ClaimType,
    ConflictClassification,
    DataOrigin,
    EventCandidateReviewStatus,
    EventStatus,
    EvidenceGapSeverity,
    EvidenceGapStatus,
    EvidenceGapType,
    EvidenceLevel,
    ExtractionReviewStatus,
    ExtractionReviewType,
    GraphEdgeType,
    GraphNodeType,
    GraphRetrievalQueryType,
    IngestionMethod,
    PipelineJobType,
    PipelineRunStatus,
    PipelineStepStatus,
    RawItemReviewStatus,
    SourceRelationshipType,
    SourceType,
    SupportType,
    TopicRunStatus,
    TosRiskLevel,
)


class ApiModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class ErrorEnvelope(ApiModel):
    error: dict


class EntityRef(ApiModel):
    id: UUID
    name: str
    entityType: str
    role: str | None = None


class SourceBrief(ApiModel):
    id: UUID
    name: str
    sourceType: SourceType
    reliabilityScore: float


class EventListItem(ApiModel):
    id: UUID
    title: str
    summary: str | None
    category: str | None
    status: EventStatus
    importanceScore: float
    confidenceScore: float
    signalScore: float
    firstSeenAt: datetime | None
    lastUpdatedAt: datetime | None
    claimCount: int
    evidenceCount: int
    sourceCount: int
    disputedClaimCount: int


class EventsListResponse(ApiModel):
    items: list[EventListItem]
    limit: int
    offset: int
    total: int


class EventDetailResponse(ApiModel):
    id: UUID
    title: str
    summary: str | None
    category: str | None
    status: EventStatus
    importanceScore: float
    confidenceScore: float
    signalScore: float
    firstSeenAt: datetime | None
    lastUpdatedAt: datetime | None
    createdAt: datetime
    updatedAt: datetime
    entities: list[EntityRef]
    sourceSummary: dict[str, int]


class ClaimItem(ApiModel):
    id: UUID
    eventId: UUID
    text: str
    claimType: ClaimType
    status: ClaimStatus
    confidenceScore: float
    evidenceCount: int
    contradictionCount: int
    createdAt: datetime
    updatedAt: datetime


class EventClaimsResponse(ApiModel):
    eventId: UUID
    items: list[ClaimItem]


class ClaimDetailResponse(ClaimItem):
    entities: list[EntityRef]


class EvidenceItem(ApiModel):
    id: UUID
    claimId: UUID
    sourceId: UUID
    rawItemId: UUID | None
    url: str | None
    evidenceText: str | None
    supportType: SupportType
    sourceReliabilityScore: float
    extractedAt: datetime
    source: SourceBrief


class EventEvidenceResponse(ApiModel):
    eventId: UUID
    items: list[EvidenceItem]


class ClaimEvidenceResponse(ApiModel):
    claimId: UUID
    items: list[EvidenceItem]


class EvidenceListResponse(ApiModel):
    items: list[EvidenceItem]


class EvidenceDetailResponse(EvidenceItem):
    claim: ClaimItem


class TimelineItem(ApiModel):
    id: UUID
    eventId: UUID
    happenedAt: datetime | None
    description: str
    sourceId: UUID | None
    rawItemId: UUID | None
    claimId: UUID | None = None
    evidenceId: UUID | None = None
    confidenceScore: float
    timelineType: str | None = None
    createdAt: datetime


class EventTimelineResponse(ApiModel):
    eventId: UUID
    items: list[TimelineItem]


class RelatedEventItem(ApiModel):
    id: UUID
    title: str
    status: EventStatus
    confidenceScore: float
    signalScore: float
    sharedEntities: list[EntityRef]


class RelatedEventsResponse(ApiModel):
    eventId: UUID
    items: list[RelatedEventItem]


class IntelligenceGraphNode(ApiModel):
    id: str
    nodeType: str
    label: str
    refId: UUID | None = None
    description: str | None = None
    status: str | None = None
    score: float | None = None
    sourceType: SourceType | None = None
    url: str | None = None
    metadata: dict = Field(default_factory=dict)


class IntelligenceGraphEdge(ApiModel):
    id: str
    source: str
    target: str
    edgeType: str
    label: str
    strength: float = Field(default=0.5, ge=0, le=1)
    explanation: str


class IntelligenceGraphSummary(ApiModel):
    matchedEvents: int
    matchedClaims: int
    matchedRawItems: int
    matchedSources: int
    relationshipCount: int
    limitations: list[str] = Field(default_factory=list)


class IntelligenceGraphResponse(ApiModel):
    goal: str
    summary: IntelligenceGraphSummary
    nodes: list[IntelligenceGraphNode]
    edges: list[IntelligenceGraphEdge]
    suggestedQuestions: list[str] = Field(default_factory=list)


class TopicRunCreateRequest(ApiModel):
    model_config = ConfigDict(extra="forbid")

    topic: str = Field(min_length=1, max_length=240)
    limit: int = Field(default=20, ge=1, le=60)
    includeSourcePlanning: bool = True


class QueryPlanItem(ApiModel):
    id: UUID
    topicRunId: UUID
    topic: str
    normalizedTopic: str
    expandedQueries: list[str]
    requiredSourceTypes: list[SourceType]
    excludedTerms: list[str]
    strategy: dict
    createdAt: datetime


class SourcePlanItem(ApiModel):
    id: UUID
    topicRunId: UUID
    sourceId: UUID | None
    sourceName: str
    decision: str
    reason: str
    canConfirmFacts: bool
    canGenerateSignal: bool
    ingestionMethod: str | None
    tosRiskLevel: str | None
    registryPolicy: dict | None
    usagePolicy: dict | None
    createdAt: datetime


class IntelligenceReportItem(ApiModel):
    id: UUID
    topicRunId: UUID
    title: str
    summary: str
    sections: list[dict]
    citations: list[dict]
    limitations: list[str]
    generatedAt: datetime
    createdAt: datetime


class TopicGraphSummary(ApiModel):
    matchedEvents: int
    matchedClaims: int
    matchedEvidence: int
    matchedRawItems: int
    matchedSources: int
    relationshipCount: int
    limitations: list[str] = Field(default_factory=list)


class TopicGraphViewItem(ApiModel):
    id: UUID
    topicRunId: UUID
    summary: TopicGraphSummary
    nodes: list[IntelligenceGraphNode]
    edges: list[IntelligenceGraphEdge]
    limitations: list[str]
    createdAt: datetime


class TopicRunItem(ApiModel):
    id: UUID
    topic: str
    normalizedTopic: str
    status: TopicRunStatus
    startedAt: datetime | None
    finishedAt: datetime | None
    parameters: dict | None
    limitations: list[str]
    errorMessage: str | None
    createdAt: datetime
    updatedAt: datetime
    queryPlan: QueryPlanItem | None = None
    sourcePlans: list[SourcePlanItem] = Field(default_factory=list)
    report: IntelligenceReportItem | None = None
    graphView: TopicGraphViewItem | None = None


class TopicRunResponse(ApiModel):
    topicRun: TopicRunItem


class TopicRunListResponse(ApiModel):
    items: list[TopicRunItem]
    limit: int
    offset: int
    total: int


class TopicRunReportResponse(ApiModel):
    report: IntelligenceReportItem


class TopicRunGraphResponse(ApiModel):
    graphView: TopicGraphViewItem


class ClaimSearchResponse(ApiModel):
    query: str
    items: list[ClaimDetailResponse]
    limit: int
    offset: int
    total: int


class SourceItem(ApiModel):
    id: UUID
    name: str
    url: str | None
    sourceType: SourceType
    reliabilityScore: float
    domainExpertise: list[str] | None
    createdAt: datetime
    updatedAt: datetime


class SourcesListResponse(ApiModel):
    items: list[SourceItem]
    limit: int
    offset: int
    total: int


class SourceCreateRequest(ApiModel):
    name: str
    url: str | None = None
    sourceType: SourceType
    reliabilityScore: float = Field(default=50, ge=0, le=100)
    domainExpertise: list[str] | None = None


class SourcePatchRequest(ApiModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = None
    url: str | None = None
    sourceType: SourceType | None = None
    reliabilityScore: float | None = Field(default=None, ge=0, le=100)
    domainExpertise: list[str] | None = None


class SourceResponse(ApiModel):
    source: SourceItem


class SourceRegistryItem(ApiModel):
    id: UUID
    sourceId: UUID
    sourceType: SourceType
    evidenceLevel: EvidenceLevel
    domainExpertise: list[str] | None
    reliabilityPrior: float
    canConfirmFacts: bool
    canGenerateSignals: bool
    requiresCorroboration: bool
    maxClaimStatusAllowed: ClaimStatus
    confirmationScope: str
    ingestionMethod: IngestionMethod
    tosRiskLevel: TosRiskLevel
    notes: str | None
    createdAt: datetime
    updatedAt: datetime


class SourceRegistryListResponse(ApiModel):
    items: list[SourceRegistryItem]
    limit: int
    offset: int
    total: int


class SourceRegistryResponse(ApiModel):
    registry: SourceRegistryItem


class SourceRegistryRequest(ApiModel):
    model_config = ConfigDict(extra="forbid")

    evidenceLevel: EvidenceLevel = EvidenceLevel.unknown
    domainExpertise: list[str] | None = None
    reliabilityPrior: float = Field(default=50, ge=0, le=100)
    canConfirmFacts: bool = False
    canGenerateSignals: bool = False
    requiresCorroboration: bool = True
    maxClaimStatusAllowed: ClaimStatus = ClaimStatus.unverified
    confirmationScope: str = "none"
    ingestionMethod: IngestionMethod = IngestionMethod.unknown
    tosRiskLevel: TosRiskLevel = TosRiskLevel.unknown
    notes: str | None = None


class SourceRegistryPatchRequest(ApiModel):
    model_config = ConfigDict(extra="forbid")

    evidenceLevel: EvidenceLevel | None = None
    domainExpertise: list[str] | None = None
    reliabilityPrior: float | None = Field(default=None, ge=0, le=100)
    canConfirmFacts: bool | None = None
    canGenerateSignals: bool | None = None
    requiresCorroboration: bool | None = None
    maxClaimStatusAllowed: ClaimStatus | None = None
    confirmationScope: str | None = None
    ingestionMethod: IngestionMethod | None = None
    tosRiskLevel: TosRiskLevel | None = None
    notes: str | None = None


class SourceUsagePolicyItem(ApiModel):
    sourceType: SourceType
    allowedEvidenceLevels: list[EvidenceLevel]
    canConfirmFacts: bool
    canGenerateSignals: bool
    requiresCorroboration: bool
    maxClaimStatusAllowed: ClaimStatus
    confirmationScopes: list[str]
    notes: str


class SourceUsagePolicyListResponse(ApiModel):
    items: list[SourceUsagePolicyItem]


class SourceUsagePolicyResponse(ApiModel):
    policy: SourceUsagePolicyItem


class SourceUsageEvaluationRequest(ApiModel):
    sourceId: UUID
    claimId: UUID | None = None
    evidenceId: UUID | None = None
    claimContext: dict | None = None


class SourceUsageEvaluationResponse(ApiModel):
    sourceId: UUID
    claimId: UUID | None
    evidenceId: UUID | None
    canConfirmClaim: bool
    canGenerateSignal: bool
    maxClaimStatusAllowed: ClaimStatus
    requiresCorroboration: bool
    allowed: bool
    violations: list[str]
    notes: list[str]


class SourceRelationshipItem(ApiModel):
    id: UUID
    sourceId: UUID
    relatedSourceId: UUID
    relationshipType: SourceRelationshipType
    rootSourceId: UUID | None
    confidenceScore: float
    notes: str | None
    createdAt: datetime
    updatedAt: datetime


class SourceRelationshipListResponse(ApiModel):
    sourceId: UUID
    items: list[SourceRelationshipItem]


class SourceRelationshipCreateRequest(ApiModel):
    sourceId: UUID
    relatedSourceId: UUID
    relationshipType: SourceRelationshipType
    rootSourceId: UUID | None = None
    confidenceScore: float = Field(default=0, ge=0, le=100)
    notes: str | None = None


class SourceRelationshipResponse(ApiModel):
    relationship: SourceRelationshipItem


class EvidenceIndependenceGroupItem(ApiModel):
    id: UUID
    claimId: UUID
    rootSourceId: UUID
    evidenceIds: list[UUID]
    independentSourceCount: int
    derivedSourceCount: int
    notes: str | None
    createdAt: datetime
    updatedAt: datetime


class ClaimIndependenceResponse(ApiModel):
    claimId: UUID
    independentSourceCount: int
    derivedSourceCount: int
    groups: list[EvidenceIndependenceGroupItem]


class EvidenceGapItem(ApiModel):
    id: UUID
    claimId: UUID
    gapType: EvidenceGapType
    description: str
    requiredSourceType: SourceType | None
    requiredEvidenceLevel: EvidenceLevel | None
    severity: EvidenceGapSeverity
    status: EvidenceGapStatus
    createdAt: datetime
    resolvedAt: datetime | None
    resolutionNotes: str | None


class EvidenceGapListResponse(ApiModel):
    claimId: UUID
    items: list[EvidenceGapItem]


class EvidenceGapCreateRequest(ApiModel):
    gapType: EvidenceGapType
    description: str
    requiredSourceType: SourceType | None = None
    requiredEvidenceLevel: EvidenceLevel | None = None
    severity: EvidenceGapSeverity = EvidenceGapSeverity.medium


class EvidenceGapPatchRequest(ApiModel):
    model_config = ConfigDict(extra="forbid")

    description: str | None = None
    severity: EvidenceGapSeverity | None = None
    status: EvidenceGapStatus | None = None
    resolutionNotes: str | None = None


class EvidenceGapResponse(ApiModel):
    gap: EvidenceGapItem


class SourceReliabilityLedgerItem(ApiModel):
    id: UUID
    sourceId: UUID
    domain: str
    historicalAccuracy: float
    correctionRate: float
    primarySourceCitationRate: float
    contradictionRate: float
    signalUsefulness: float
    sampleSize: int
    confidenceInterval: float
    lastEvaluatedAt: datetime | None
    notes: str | None
    createdAt: datetime
    updatedAt: datetime


class SourceReliabilityLedgerListResponse(ApiModel):
    sourceId: UUID
    items: list[SourceReliabilityLedgerItem]


class SourceReliabilityLedgerCreateRequest(ApiModel):
    domain: str
    historicalAccuracy: float = Field(default=0, ge=0, le=100)
    correctionRate: float = Field(default=0, ge=0, le=100)
    primarySourceCitationRate: float = Field(default=0, ge=0, le=100)
    contradictionRate: float = Field(default=0, ge=0, le=100)
    signalUsefulness: float = Field(default=0, ge=0, le=100)
    sampleSize: int = Field(default=0, ge=0)
    confidenceInterval: float = Field(default=0, ge=0, le=100)
    lastEvaluatedAt: datetime | None = None
    notes: str | None = None


class SourceReliabilityLedgerResponse(ApiModel):
    ledgerEntry: SourceReliabilityLedgerItem


class SourceReliabilitySummaryResponse(ApiModel):
    sourceId: UUID
    domains: dict[str, dict]
    currentReliabilityScore: float


class ConflictMatrixClaim(ApiModel):
    claimId: UUID
    text: str
    claimType: ClaimType
    status: ClaimStatus
    confidenceScore: float


class ConflictMatrixSourceGroup(ApiModel):
    groupId: str
    rootSourceId: UUID
    sourceIds: list[UUID]
    sourceNames: list[str]
    sourceTypes: list[SourceType]
    independent: bool


class ConflictMatrixCell(ApiModel):
    claimId: UUID
    sourceGroupId: str
    classification: ConflictClassification
    evidenceIds: list[UUID]
    supportTypes: list[SupportType]
    notes: str


class SourceConflictMatrixResponse(ApiModel):
    eventId: UUID
    claims: list[ConflictMatrixClaim]
    sourceGroups: list[ConflictMatrixSourceGroup]
    matrix: list[ConflictMatrixCell]


class RawItemItem(ApiModel):
    id: UUID
    sourceId: UUID
    sourceType: SourceType
    url: str
    canonicalUrl: str | None
    title: str
    snippet: str | None
    rawText: str | None
    author: str | None
    publishedAt: datetime | None
    fetchedAt: datetime
    language: str
    rawHash: str | None
    contentHash: str | None
    reviewStatus: RawItemReviewStatus
    dataOrigin: DataOrigin
    reviewedAt: datetime | None
    reviewNotes: str | None
    ignoredAt: datetime | None
    duplicateOfRawItemId: UUID | None
    pipelineRunId: UUID | None
    ingestionMetadata: dict | None
    adminMetadata: dict | None
    createdAt: datetime
    source: SourceBrief


class RawItemListResponse(ApiModel):
    items: list[RawItemItem]
    limit: int
    offset: int
    total: int


class RawItemResponse(ApiModel):
    rawItem: RawItemItem


class RawItemPatchRequest(ApiModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = None
    snippet: str | None = None
    rawText: str | None = None
    language: str | None = None
    reviewStatus: RawItemReviewStatus | None = None
    reviewNotes: str | None = None


class RawItemCreateEventCandidateRequest(ApiModel):
    title: str | None = None
    summary: str | None = None
    category: str | None = None


class RawItemAttachToEventRequest(ApiModel):
    eventId: UUID
    relevanceScore: float = Field(default=50, ge=0, le=100)


class RawItemDuplicateItem(ApiModel):
    rawItem: RawItemItem
    reason: str
    score: float


class RawItemDuplicatesResponse(ApiModel):
    rawItemId: UUID
    items: list[RawItemDuplicateItem]


class AdminEventCandidateResponse(ApiModel):
    eventId: UUID
    rawItemId: UUID
    status: EventStatus


class RawItemAttachToEventResponse(ApiModel):
    eventId: UUID
    rawItemId: UUID
    relevanceScore: float


class FetchSourcesRequest(ApiModel):
    sourceIds: list[UUID] | None = None
    limitPerSource: int = Field(default=10, ge=1, le=50)
    dryRun: bool = False


class PipelineStepLogItem(ApiModel):
    id: UUID
    runId: UUID
    stepName: str
    status: PipelineStepStatus
    sourceId: UUID | None
    inputCount: int
    outputCount: int
    errorCount: int
    message: str | None
    details: dict | None
    startedAt: datetime | None
    finishedAt: datetime | None
    createdAt: datetime


class PipelineRunItem(ApiModel):
    id: UUID
    jobType: PipelineJobType
    status: PipelineRunStatus
    startedAt: datetime | None
    finishedAt: datetime | None
    sourceCount: int
    fetchedCount: int
    insertedCount: int
    duplicateCount: int
    skippedCount: int
    failedCount: int
    errorMessage: str | None
    parameters: dict | None
    createdAt: datetime
    steps: list[PipelineStepLogItem]


class PipelineRunResponse(ApiModel):
    pipelineRun: PipelineRunItem


class PipelineRunListResponse(ApiModel):
    items: list[PipelineRunItem]
    limit: int
    offset: int
    total: int


class ExtractionRunStepItem(ApiModel):
    id: UUID
    runId: UUID
    extractionRunId: UUID
    stepName: str
    status: PipelineStepStatus
    inputCount: int
    outputCount: int
    errorCount: int
    itemsProcessed: int
    message: str | None
    errorMessage: str | None
    details: dict | None
    metadata: dict | None
    startedAt: datetime | None
    finishedAt: datetime | None
    createdAt: datetime


class ExtractionReviewItemRead(ApiModel):
    id: UUID
    runId: UUID
    extractionRunId: UUID
    rawItemId: UUID
    reviewType: ExtractionReviewType
    status: ExtractionReviewStatus
    payload: dict
    proposedPayload: dict
    validationErrors: list | None
    reviewerNotes: str | None
    approvedAt: datetime | None
    rejectedAt: datetime | None
    revisedAt: datetime | None
    reviewedAt: datetime | None
    entityId: UUID | None
    claimId: UUID | None
    evidenceId: UUID | None
    evidenceGapId: UUID | None
    metadata: dict | None
    createdAt: datetime


class ExtractionRunItem(ApiModel):
    id: UUID
    rawItemId: UUID
    status: PipelineRunStatus
    providerName: str | None
    modelName: str | None
    startedAt: datetime | None
    finishedAt: datetime | None
    inputCount: int
    outputCount: int
    errorCount: int
    entitiesExtracted: int
    claimsExtracted: int
    evidenceItemsExtracted: int
    contradictionsDetected: int
    rejectedItems: int
    errorMessage: str | None
    metadata: dict | None
    createdAt: datetime
    steps: list[ExtractionRunStepItem]
    reviewItems: list[ExtractionReviewItemRead] = Field(default_factory=list)


class ExtractionRunResponse(ApiModel):
    extractionRun: ExtractionRunItem


class ExtractionRunListResponse(ApiModel):
    items: list[ExtractionRunItem]
    limit: int
    offset: int
    total: int


class ExtractionRunResultsResponse(ApiModel):
    extractionRunId: UUID
    items: list[ExtractionReviewItemRead]


class ExtractionReviewItemListResponse(ApiModel):
    items: list[ExtractionReviewItemRead]
    limit: int
    offset: int
    total: int


class ExtractionReviewItemResponse(ApiModel):
    reviewItem: ExtractionReviewItemRead


class ExtractionReviewActionRequest(ApiModel):
    reviewerNotes: str | None = None


class RawItemExtractionStatusResponse(ApiModel):
    rawItemId: UUID
    latestRunId: UUID | None
    latestStatus: PipelineRunStatus | None
    pendingReviewCount: int


class RawItemExtractedClaimsResponse(ApiModel):
    rawItemId: UUID
    items: list[ExtractionReviewItemRead]


class ScoreExplanationItem(ApiModel):
    id: UUID
    targetType: str
    targetId: UUID
    claimId: UUID | None
    eventId: UUID | None
    confidenceScore: float
    confidenceBand: str
    signalScore: float
    signalBand: str
    status: str
    components: dict
    reasons: list[str]
    limitations: list[str]
    evidenceGaps: list[dict]
    createdAt: datetime


class ScoreResponse(ApiModel):
    score: ScoreExplanationItem


class ScoreExplanationResponse(ApiModel):
    scoreExplanation: ScoreExplanationItem


class GraphBuildRequest(ApiModel):
    rebuild: bool = True


class GraphBuildRunItem(ApiModel):
    id: UUID
    status: PipelineRunStatus
    startedAt: datetime | None
    finishedAt: datetime | None
    nodesCreated: int
    edgesCreated: int
    errorMessage: str | None
    metadata: dict | None
    createdAt: datetime


class GraphBuildRunResponse(ApiModel):
    graphBuildRun: GraphBuildRunItem


class GraphBuildRunListResponse(ApiModel):
    items: list[GraphBuildRunItem]
    limit: int
    offset: int
    total: int


class GraphNodeItem(ApiModel):
    id: UUID
    nodeType: GraphNodeType
    refId: UUID
    label: str
    properties: dict
    createdAt: datetime
    updatedAt: datetime


class GraphEdgeItem(ApiModel):
    id: UUID
    sourceNodeId: UUID
    targetNodeId: UUID
    edgeType: GraphEdgeType
    weight: float
    confidence: float
    properties: dict
    createdAt: datetime
    updatedAt: datetime


class GraphNeighborhoodResponse(ApiModel):
    nodes: list[GraphNodeItem]
    edges: list[GraphEdgeItem]
    limitations: list[str]


class GraphRetrieveRequest(ApiModel):
    queryType: GraphRetrievalQueryType
    queryPayload: dict = Field(default_factory=dict)


class GraphRetrieveResponse(ApiModel):
    queryType: GraphRetrievalQueryType
    queryPayload: dict
    nodes: list[GraphNodeItem]
    edges: list[GraphEdgeItem]
    evidencePaths: list[dict]
    sourcePaths: list[dict]
    limitations: list[str]
    traceId: UUID


class GraphTraceItem(ApiModel):
    id: UUID
    queryType: GraphRetrievalQueryType
    queryPayload: dict
    retrievedNodeIds: list[str]
    retrievedEdgeIds: list[str]
    evidenceIds: list[str]
    claimIds: list[str]
    eventIds: list[str]
    sourceIds: list[str]
    trace: dict
    createdAt: datetime


class GraphTraceResponse(ApiModel):
    trace: GraphTraceItem


class ScoringRunStepItem(ApiModel):
    id: UUID
    scoringRunId: UUID
    stepName: str
    status: PipelineStepStatus
    statusAlias: str
    startedAt: datetime | None
    finishedAt: datetime | None
    itemsProcessed: int
    errorMessage: str | None
    metadata: dict | None
    createdAt: datetime


class ScoringRunItem(ApiModel):
    id: UUID
    targetType: str
    targetId: UUID | None
    status: PipelineRunStatus
    statusAlias: str
    startedAt: datetime | None
    finishedAt: datetime | None
    claimsScored: int
    eventsUpdated: int
    errorMessage: str | None
    metadata: dict | None
    createdAt: datetime
    steps: list[ScoringRunStepItem]


class ScoringRunResponse(ApiModel):
    scoringRun: ScoringRunItem


class ScoringRunListResponse(ApiModel):
    items: list[ScoringRunItem]
    limit: int
    offset: int
    total: int


class LowConfidenceHighSignalItem(ApiModel):
    claim: ClaimItem
    scoreExplanation: ScoreExplanationItem


class LowConfidenceHighSignalResponse(ApiModel):
    items: list[LowConfidenceHighSignalItem]


class DisputedClaimsResponse(ApiModel):
    items: list[ClaimItem]


class ClaimsWithOpenEvidenceGapsResponse(ApiModel):
    items: list[ClaimItem]


class EventCandidateItemRead(ApiModel):
    id: UUID
    eventCandidateId: UUID
    rawItemId: UUID
    claimId: UUID | None
    relevanceScore: float
    reason: str | None
    createdAt: datetime
    rawItem: RawItemItem | None = None
    claim: ClaimItem | None = None


class EventCandidateRead(ApiModel):
    id: UUID
    title: str
    summary: str | None
    status: EventStatus
    clusterConfidence: float
    candidateReason: str | None
    sourceDiversityScore: float
    entityOverlapScore: float
    claimOverlapScore: float
    timeWindowStart: datetime | None
    timeWindowEnd: datetime | None
    reviewStatus: EventCandidateReviewStatus
    metadata: dict | None
    createdAt: datetime
    updatedAt: datetime
    items: list[EventCandidateItemRead] = Field(default_factory=list)


class EventCandidateResponse(ApiModel):
    eventCandidate: EventCandidateRead


class EventCandidateListResponse(ApiModel):
    items: list[EventCandidateRead]
    limit: int
    offset: int
    total: int


class EventCandidateGenerateRequest(ApiModel):
    limit: int = Field(default=200, ge=1, le=1000)


class EventCandidateGenerateResponse(ApiModel):
    clusteringRun: "ClusteringRunItem"


class EventCandidateRejectRequest(ApiModel):
    reason: str | None = None


class EventCandidateMergeRequest(ApiModel):
    eventId: UUID


class EventCandidateApproveResponse(ApiModel):
    event: EventDetailResponse


class ClusteringRunStepItem(ApiModel):
    id: UUID
    clusteringRunId: UUID
    stepName: str
    status: PipelineStepStatus
    statusAlias: str
    startedAt: datetime | None
    finishedAt: datetime | None
    itemsProcessed: int
    errorMessage: str | None
    metadata: dict | None
    createdAt: datetime


class ClusteringRunItem(ApiModel):
    id: UUID
    status: PipelineRunStatus
    statusAlias: str
    startedAt: datetime | None
    finishedAt: datetime | None
    rawItemsProcessed: int
    claimsProcessed: int
    candidatesCreated: int
    errorMessage: str | None
    metadata: dict | None
    createdAt: datetime
    steps: list[ClusteringRunStepItem]


class ClusteringRunResponse(ApiModel):
    clusteringRun: ClusteringRunItem


class ClusteringRunListResponse(ApiModel):
    items: list[ClusteringRunItem]
    limit: int
    offset: int
    total: int


class EventLifecycleResponse(ApiModel):
    eventId: UUID
    status: EventStatus
    reasons: list[str]
    limitations: list[str]
