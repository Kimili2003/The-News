# Data Model Contract

## Canonical Enums

### EventStatus

- `weak_signal`
- `reported`
- `confirmed`
- `disputed`
- `debunked`
- `resolved`
- `developing`

### ClaimType

- `verified_fact`
- `reported_claim`
- `community_signal`
- `opinion`
- `inference`
- `prediction`
- `disputed_claim`

### ClaimStatus

- `confirmed`
- `supported`
- `unverified`
- `disputed`
- `contradicted`
- `false`
- `unclear`

### SupportType

- `supports`
- `contradicts`
- `mentions`
- `context`
- `primary_evidence`
- `secondary_report`

### SourceType

- `official`
- `government`
- `company`
- `academic`
- `news`
- `forum`
- `social`
- `github`
- `database`

### EvidenceLevel

- `primary`
- `official_statement`
- `primary_record`
- `independent_report`
- `secondary_report`
- `expert_analysis`
- `community_signal`
- `social_signal`
- `unknown`

### IngestionMethod

- `rss`
- `api`
- `manual`
- `webhook`
- `scraper_allowed`
- `scraper_restricted`
- `dataset`
- `unknown`

### TosRiskLevel

- `low`
- `medium`
- `high`
- `prohibited`
- `unknown`

### SourceRelationshipType

- `independent`
- `same_owner`
- `syndicated_from`
- `cites`
- `quotes`
- `copies`
- `derived_from`
- `republished_from`
- `unknown`

### EvidenceGapType

- `missing_official_confirmation`
- `missing_independent_report`
- `missing_primary_source`
- `missing_technical_benchmark`
- `missing_contradiction_check`
- `missing_source_independence`
- `missing_domain_expert_analysis`
- `insufficient_direct_evidence`
- `only_community_signal`
- `only_secondary_reports`

### EvidenceGapSeverity

- `low`
- `medium`
- `high`
- `blocking`

### EvidenceGapStatus

- `open`
- `resolved`
- `waived`

### ConflictClassification

- `supports`
- `contradicts`
- `mentions`
- `context`
- `no_evidence`

### RawItemReviewStatus

- `pending`
- `reviewed`
- `ignored`
- `event_candidate_created`
- `attached_to_event`

### DataOrigin

- `manual`
- `real_ingestion`
- `real_extraction`
- `review_approved`
- `imported`
- `seed`
- `fixture`

Only `seed` and `fixture` are development/non-real origins. Ask AI, real extraction, and production-facing intelligence paths must exclude or block those origins.

### PipelineRunStatus

- `queued`
- `running`
- `succeeded`
- `failed`
- `partial`

### PipelineStepStatus

- `pending`
- `running`
- `succeeded`
- `failed`
- `skipped`

### PipelineJobType

- `fetch_sources`

### ExtractionReviewType

- `entity`
- `claim`
- `evidence_link`
- `contradiction`
- `evidence_gap`

### ExtractionReviewStatus

- `pending`
- `approved`
- `rejected`
- `needs_revision`
- `auto_approved`

### EvaluationSampleType

- `event_clustering`
- `claim_extraction`
- `evidence_linking`
- `citation_correctness`
- `ask_answer`
- `graph_retrieval`
- `confidence_scoring`
- `signal_scoring`
- `source_policy`
- `contradiction_detection`

### EvaluationTargetType

- `event`
- `claim`
- `evidence`
- `ask_run`
- `graph_trace`
- `source`
- `pipeline_run`

### EvaluationSampleStatus

- `pending`
- `reviewed`
- `failed`
- `passed`
- `needs_fix`
- `ignored`

### EvaluationEvaluatorType

- `automated`
- `manual`
- `hybrid`

### QAFindingSeverity

- `low`
- `medium`
- `high`
- `critical`

### QAFindingCategory

- `fake_implementation`
- `unsupported_claim`
- `invalid_citation`
- `source_policy_violation`
- `community_signal_as_fact`
- `confidence_signal_mix`
- `graph_path_invalid`
- `ask_hallucination`
- `missing_test`
- `api_contract_mismatch`
- `frontend_misrepresentation`
- `scoring_error`
- `evidence_gap_hidden`
- `contradiction_hidden`

### QAFindingStatus

- `open`
- `resolved`
- `ignored`

## Entity Contracts

Each entity section states whether `SourceType`, `ClaimType`, and `SupportType` apply directly. `N/A` means the enum does not classify that entity directly, though related records may still use it.

### Source

Purpose: Represents an origin of information.

Required fields:

- `id: string`
- `name: string`
- `url: string`
- `sourceType: SourceType`
- `reliabilityScore: number`
- `createdAt: string`
- `updatedAt: string`

Optional fields:

- `description: string`
- `domainExpertise: string[]`
- `politicalBias: string`
- `country: string`
- `language: string`
- `termsUrl: string`
- `metadata: object`

Relationships:

- Has many `RawItem`.
- Has many `Evidence`.
- May be referenced by `TimelineItem`.

Status enum: none in Step 1.

Allowed source types: all `SourceType` values.

Allowed claim types: N/A.

Allowed evidence support types: N/A.

### RawItem

Purpose: Stores normalized source material before extraction or clustering.

Required fields:

- `id: string`
- `sourceId: string`
- `url: string`
- `title: string`
- `fetchedAt: string`
- `rawHash: string`
- `sourceType: SourceType`
- `language: string`
- `dataOrigin: DataOrigin`

Optional fields:

- `text: string`
- `snippet: string`
- `author: string`
- `publishedAt: string`
- `canonicalUrl: string`
- `contentHash: string`
- `ingestionMetadata: object`
- `reviewStatus: RawItemReviewStatus`
- `reviewedAt: string`
- `reviewNotes: string`
- `ignoredAt: string`
- `duplicateOfRawItemId: string`
- `pipelineRunId: string`
- `metadata: object`

Relationships:

- Belongs to `Source`.
- May produce many `Claim`.
- May produce many `Evidence`.
- May be attached to one or more `Event`.

Status enum: `RawItemReviewStatus` is used for Step 5 admin review state. It is not a claim, evidence, or truth status.

Allowed source types: all `SourceType` values.

Allowed claim types: N/A.

Allowed evidence support types: N/A.

### PipelineRun

Purpose: Records an observable ingestion/admin pipeline job run.

Required fields:

- `id: string`
- `jobType: PipelineJobType`
- `status: PipelineRunStatus`
- `sourceCount: number`
- `fetchedCount: number`
- `insertedCount: number`
- `duplicateCount: number`
- `skippedCount: number`
- `failedCount: number`
- `createdAt: string`

Optional fields:

- `startedAt: string`
- `finishedAt: string`
- `errorMessage: string`
- `parameters: object`

Relationships:

- Has many `PipelineStepLog`.
- May have many normalized `RawItem` records.

Allowed source types: N/A.

Allowed claim types: N/A.

Allowed evidence support types: N/A.

### PipelineStepLog

Purpose: Records per-step input, output, skip, and error information for pipeline observability.

Required fields:

- `id: string`
- `runId: string`
- `stepName: string`
- `status: PipelineStepStatus`
- `inputCount: number`
- `outputCount: number`
- `errorCount: number`
- `entitiesExtracted: number`
- `claimsExtracted: number`
- `evidenceItemsExtracted: number`
- `contradictionsDetected: number`
- `rejectedItems: number`
- `createdAt: string`

Optional fields:

- `sourceId: string`
- `message: string`
- `details: object`
- `startedAt: string`
- `finishedAt: string`

Relationships:

- Belongs to `PipelineRun`.
- May reference a `Source`.

Allowed source types: N/A.

Allowed claim types: N/A.

Allowed evidence support types: N/A.

### IngestionDryRun

Purpose: Stores source ingestion dry-run reports without writing RawItems.

Required fields:

- `id: string`
- `startedAt: string`
- `sourceCount: number`
- `fetchedCount: number`
- `duplicateCount: number`
- `blockedCount: number`
- `errorCount: number`
- `createdAt: string`

Optional fields:

- `finishedAt: string`
- `parameters: object`
- `report: object`

Relationships: none required.

Allowed source types: N/A.

Allowed claim types: N/A.

Allowed evidence support types: N/A.

### RealDataTrial

Purpose: Stores aggregate readiness metrics for real-data cutover trials.

Required fields:

- `id: string`
- `status: PipelineRunStatus`
- `startedAt: string`
- `sourceCount: number`
- `rawItemsInserted: number`
- `duplicateRate: number`
- `extractionSampleCount: number`
- `claimSupportAccuracy: number`
- `citationCorrectness: number`
- `unsupportedInferenceRate: number`
- `communitySignalAsFactCount: number`
- `fakeGraphPathCount: number`
- `askAiUnsupportedAnswerCount: number`
- `criticalFindingsCount: number`
- `createdAt: string`

Optional fields:

- `finishedAt: string`
- `metadata: object`

Relationships: none required.

Allowed source types: N/A.

Allowed claim types: N/A.

Allowed evidence support types: N/A.

### Event

Purpose: Represents a real-world development or issue tracked across sources.

Required fields:

- `id: string`
- `title: string`
- `summary: string`
- `status: EventStatus`
- `importanceScore: number`
- `confidenceScore: number`
- `signalScore: number`
- `firstSeenAt: string`
- `lastUpdatedAt: string`
- `createdAt: string`
- `updatedAt: string`
- `dataOrigin: DataOrigin`

Optional fields:

- `category: string`
- `region: string[]`
- `uncertainty: string`
- `impactSummary: string`
- `metadata: object`

Relationships:

- Has many `Claim`.
- Has many `Evidence` through claims.
- Has many `Entity`.
- Has many `TimelineItem`.
- Has many `CommunitySignal`.
- May relate to many other `Event`.
- May be referenced by `WatchlistItem`.

Status enum: `EventStatus`.

Allowed source types: N/A directly; event evidence and raw items retain their own source types.

Allowed claim types: N/A directly; event claims may use all `ClaimType` values.

Allowed evidence support types: N/A directly; event evidence may use all `SupportType` values.

### Claim

Purpose: Represents a specific statement that can be supported, contradicted, mentioned, or contextualized by evidence.

Required fields:

- `id: string`
- `eventId: string`
- `text: string`
- `claimType: ClaimType`
- `status: ClaimStatus`
- `confidenceScore: number`
- `evidenceCount: number`
- `contradictionCount: number`
- `uncertainty: string`
- `createdAt: string`
- `updatedAt: string`
- `dataOrigin: DataOrigin`

Optional fields:

- `rawItemId: string`
- `extractedBy: string`
- `extractionConfidence: number`
- `reviewStatus: string`
- `metadata: object`

Relationships:

- Belongs to `Event`.
- Has many `Evidence`.
- Has many `Entity`.
- May be related to other `Claim`.

Status enum: `ClaimStatus`.

Allowed claim types: all `ClaimType` values.

Allowed source types: N/A directly; linked evidence and raw items retain source types.

Allowed evidence support types: N/A directly; linked `Evidence` records may use all `SupportType` values.

### Evidence

Purpose: Connects a claim to source-backed material and declares how that material relates to the claim.

Required fields:

- `id: string`
- `claimId: string`
- `sourceId: string`
- `url: string`
- `supportType: SupportType`
- `sourceReliabilityScore: number`
- `extractedAt: string`
- `createdAt: string`
- `dataOrigin: DataOrigin`

Optional fields:

- `rawItemId: string`
- `title: string`
- `evidenceText: string`
- `quotedSpan: string`
- `publishedAt: string`
- `metadata: object`

Relationships:

- Belongs to `Claim`.
- Belongs to `Source`.
- May reference `RawItem`.

Status enum: none in Step 1.

Allowed evidence support types: all `SupportType` values.

Allowed source types: N/A directly; the linked `Source` carries the source type.

Allowed claim types: N/A directly; the linked `Claim` carries the claim type.

### Entity

Purpose: Represents people, companies, labs, technologies, policies, products, papers, governments, and other named objects involved in events and claims.

Required fields:

- `id: string`
- `name: string`
- `entityType: string`
- `createdAt: string`
- `updatedAt: string`
- `dataOrigin: DataOrigin`

Optional fields:

- `description: string`
- `aliases: string[]`
- `homepageUrl: string`
- `metadata: object`

Relationships:

- Many-to-many with `Event`.
- Many-to-many with `Claim`.
- May appear in `RawItem`.

Status enum: none in Step 1.

Allowed source types: N/A.

Allowed claim types: N/A.

Allowed evidence support types: N/A.

### TimelineItem

Purpose: Represents dated event evolution backed by source material.

Required fields:

- `id: string`
- `eventId: string`
- `happenedAt: string`
- `description: string`
- `confidenceScore: number`
- `createdAt: string`
- `dataOrigin: DataOrigin`

Optional fields:

- `sourceId: string`
- `claimId: string`
- `evidenceId: string`
- `metadata: object`

Relationships:

- Belongs to `Event`.
- May reference `Source`, `Claim`, or `Evidence`.

Status enum: none in Step 1.

Allowed source types: N/A directly; linked source/evidence records retain source types.

Allowed claim types: N/A directly; linked claims retain claim types.

Allowed evidence support types: N/A directly; linked evidence retains support type.

### CommunitySignal

Purpose: Represents community or social signals without treating them as confirmed facts.

Required fields:

- `id: string`
- `platform: string`
- `topic: string`
- `volumeScore: number`
- `sentiment: string`
- `credibilityScore: number`
- `firstSeenAt: string`
- `lastSeenAt: string`
- `createdAt: string`
- `dataOrigin: DataOrigin`

Optional fields:

- `eventId: string`
- `sourceId: string`
- `relatedClaimIds: string[]`
- `sampleUrls: string[]`
- `metadata: object`

Relationships:

- May belong to `Event`.
- May reference many `Claim`.
- May reference `Source`.

Status enum: none in Step 1.

Allowed source types: usually `forum`, `social`, or `github`.

Allowed claim types: `community_signal` when represented as a related claim; N/A for the CommunitySignal record itself.

Allowed evidence support types: usually `mentions` or `context` when represented as evidence; N/A for the CommunitySignal record itself.

### Watchlist

Purpose: Represents a user or team collection of topics, entities, sources, or events to monitor.

Required fields:

- `id: string`
- `name: string`
- `createdAt: string`
- `updatedAt: string`

Optional fields:

- `ownerId: string`
- `description: string`
- `metadata: object`

Relationships:

- Has many `WatchlistItem`.

Status enum: none in Step 1.

Allowed source types: N/A.

Allowed claim types: N/A.

Allowed evidence support types: N/A.

### WatchlistItem

Purpose: Represents one monitored target within a watchlist.

Required fields:

- `id: string`
- `watchlistId: string`
- `itemType: string`
- `label: string`
- `createdAt: string`

Optional fields:

- `entityId: string`
- `eventId: string`
- `sourceId: string`
- `query: string`
- `metadata: object`

Relationships:

- Belongs to `Watchlist`.
- May reference `Entity`, `Event`, or `Source`.

### EvaluationSample

Purpose: Stores a real-record sample selected for automated, manual, or hybrid evaluation. Samples must never point at fabricated targets.

Required fields:

- `id: string`
- `sampleType: EvaluationSampleType`
- `targetType: EvaluationTargetType`
- `targetId: string`
- `status: EvaluationSampleStatus`
- `createdAt: string`

Optional fields:

- `sourceId: string`
- `eventId: string`
- `claimId: string`
- `evidenceId: string`
- `askRunId: string`
- `graphTraceId: string`
- `assignedTo: string`
- `reviewedAt: string`
- `metadata: object`

Relationships:

- May reference Source, Event, Claim, Evidence, AskRun, or GraphRetrievalTrace.
- Has many `EvaluationResult`.

### EvaluationResult

Purpose: Stores one evaluator result for one sample and one metric.

Required fields:

- `id: string`
- `sampleId: string`
- `metricName: string`
- `score: number`
- `passed: boolean`
- `evaluatorType: EvaluationEvaluatorType`
- `createdAt: string`

Optional fields:

- `notes: string`
- `metadata: object`

Relationships:

- Belongs to `EvaluationSample`.

### EvaluationRun

Purpose: Records a synchronous evaluation run over generated real-record samples.

Required fields:

- `id: string`
- `runType: string`
- `status: PipelineRunStatus`
- `startedAt: string`
- `samplesCreated: number`
- `samplesEvaluated: number`
- `passCount: number`
- `failCount: number`

Optional fields:

- `finishedAt: string`
- `errorMessage: string`
- `metadata: object`

### QAFinding

Purpose: Stores QA audit or evaluator findings that require review or repair.

Required fields:

- `id: string`
- `severity: QAFindingSeverity`
- `category: QAFindingCategory`
- `title: string`
- `description: string`
- `status: QAFindingStatus`
- `createdAt: string`

Optional fields:

- `affectedFile: string`
- `affectedObjectType: string`
- `affectedObjectId: string`
- `resolvedAt: string`
- `resolutionNotes: string`

Status enum: none in Step 1.

Allowed source types: N/A directly; source-target watchlist items may reference any `SourceType`.

Allowed claim types: N/A.

Allowed evidence support types: N/A.

### SourceRegistry

Purpose: Stores source-level evidence policy metadata. Sources are not simple URLs; they have evidence authority, signal permissions, corroboration requirements, and terms-of-service risk.

Required fields:

- `id: string`
- `sourceId: string`
- `sourceType: SourceType`
- `evidenceLevel: EvidenceLevel`
- `reliabilityPrior: number`
- `canConfirmFacts: boolean`
- `canGenerateSignals: boolean`
- `requiresCorroboration: boolean`
- `maxClaimStatusAllowed: ClaimStatus`
- `confirmationScope: string`
- `ingestionMethod: IngestionMethod`
- `tosRiskLevel: TosRiskLevel`
- `createdAt: string`
- `updatedAt: string`

Optional fields:

- `domainExpertise: string[]`
- `notes: string`

Relationships:

- Belongs to `Source`.

Rules:

- `forum` and `social` sources cannot set `canConfirmFacts=true` or `maxClaimStatusAllowed=confirmed`.
- `community_signal` and `social_signal` evidence levels cannot directly confirm facts.
- `news` sources can support reported claims but cannot directly allow confirmed claim status.
- `tosRiskLevel=prohibited` means the source must not be ingested.

### SourceRelationship

Purpose: Tracks whether two sources are independent or derived from the same root source.

Required fields:

- `id: string`
- `sourceId: string`
- `relatedSourceId: string`
- `relationshipType: SourceRelationshipType`
- `confidenceScore: number`
- `createdAt: string`
- `updatedAt: string`

Optional fields:

- `rootSourceId: string`
- `notes: string`

Relationships:

- Belongs to `Source`.
- References related/root `Source` records.

Rules:

- Reports that copy, syndicate, quote, cite, derive from, or republish the same root source must not count as independent confirmations.
- `unknown` relationships must not be promoted into high-confidence independent support.

### EvidenceIndependenceGroup

Purpose: Stores claim-level source independence grouping for evidence.

Required fields:

- `id: string`
- `claimId: string`
- `rootSourceId: string`
- `evidenceIds: string[]`
- `independentSourceCount: number`
- `derivedSourceCount: number`
- `createdAt: string`
- `updatedAt: string`

Optional fields:

- `notes: string`

Relationships:

- Belongs to `Claim`.
- References root `Source`.

Rules:

- Multiple evidence items derived from the same root source count as one independent source group.
- Number of links is not equal to number of independent sources.

### EvidenceGap

Purpose: Tracks missing evidence required to upgrade, downgrade, or resolve a claim.

Required fields:

- `id: string`
- `claimId: string`
- `gapType: EvidenceGapType`
- `description: string`
- `severity: EvidenceGapSeverity`
- `status: EvidenceGapStatus`
- `createdAt: string`

Optional fields:

- `requiredSourceType: SourceType`
- `requiredEvidenceLevel: EvidenceLevel`
- `resolvedAt: string`
- `resolutionNotes: string`

Relationships:

- Belongs to `Claim`.

Rules:

- Low-confidence community claims require missing official confirmation gaps.
- Claims with only secondary reports require missing primary source gaps.
- Gaps may be resolved or waived but must remain auditable.

### SourceReliabilityLedger

Purpose: Tracks source reliability by domain over time without overwriting history.

Required fields:

- `id: string`
- `sourceId: string`
- `domain: string`
- `historicalAccuracy: number`
- `correctionRate: number`
- `primarySourceCitationRate: number`
- `contradictionRate: number`
- `signalUsefulness: number`
- `sampleSize: number`
- `confidenceInterval: number`
- `createdAt: string`
- `updatedAt: string`

Optional fields:

- `lastEvaluatedAt: string`
- `notes: string`

Relationships:

- Belongs to `Source`.

Rules:

- Reliability is domain-specific.
- A source may be strong in one domain and weak in another.
- Ledger entries are historical audit records; `Source.reliabilityScore` is only a current summary.

## Source Type Rules

- `official`, `government`, `company`, and `academic` sources can provide primary or high-quality evidence, depending on context.
- `news` sources can support reported claims and provide secondary reports.
- `forum`, `social`, and `github` sources can provide community signals, early evidence, or project activity, but must not automatically confirm facts.
- `database` sources can support facts when provenance and freshness are known.

## Claim Type Rules

- `verified_fact`: requires primary evidence or strong corroboration.
- `reported_claim`: requires attribution to reporting sources.
- `community_signal`: requires community source metadata and must not be displayed as fact.
- `opinion`: must be attributed to the speaker/source.
- `inference`: must cite the facts and reasoning inputs.
- `prediction`: must be labeled as forward-looking and uncertain.
- `disputed_claim`: requires conflicting evidence or explicit dispute status.

## Evidence Support Rules

- `supports`: evidence directly supports the claim.
- `contradicts`: evidence directly conflicts with the claim.
- `mentions`: evidence mentions the topic but does not prove the claim.
- `context`: evidence provides background only.
- `primary_evidence`: evidence is from an original or authoritative source.
- `secondary_report`: evidence is a report or analysis based on other sources.

## Step 2 Implementation Status

Implemented in `backend/app/models/`:

- `Source`
- `RawItem`
- `Event`
- `Claim`
- `Evidence`
- `Entity`
- `TimelineItem`
- `CommunitySignal`
- `Watchlist`
- `WatchlistItem`
- Association tables: `event_items`, `event_entities`, `claim_entities`

Canonical enum values are defined in `backend/app/models/enums.py`. Pydantic schemas in `backend/app/schemas/` validate enum values before persistence. The initial Alembic migration is `backend/alembic/versions/0001_initial_schema.py`.

Embeddings are intentionally not implemented in Step 2. The local PostgreSQL image is pgvector-capable, but vector columns should be added only when retrieval/scoring requirements and pgvector SQLAlchemy integration are introduced cleanly.

## Step 4A Source Intelligence Status

Implemented in `backend/app/models/source_intelligence.py`:

- `SourceRegistry`
- `SourceRelationship`
- `EvidenceIndependenceGroup`
- `EvidenceGap`
- `SourceReliabilityLedger`

Source intelligence enums are defined in `backend/app/models/enums.py`. The Alembic migration is `backend/alembic/versions/0002_source_intelligence_layer.py`. Source intelligence governs how evidence can be used before ingestion, extraction, evidence linking, scoring, Ask AI, or GraphRAG are implemented.

## Step 6 Extraction Review Status

Implemented in `backend/app/models/extraction.py`:

- `ExtractionRun`
- `ExtractionRunStep`
- `ExtractionReviewItem`

The Alembic migration is `backend/alembic/versions/0004_extraction_review_pipeline.py`. Extraction outputs are review candidates until explicitly approved. Rejected or revision-requested candidates must not become production intelligence.

### ExtractionRun

Purpose: Records one source-aware AI extraction attempt for a reviewed RawItem.

Required fields:

- `id: string`
- `rawItemId: string`
- `status: PipelineRunStatus`
- `inputCount: number`
- `outputCount: number`
- `errorCount: number`
- `createdAt: string`

Optional fields:

- `providerName: string`
- `modelName: string`
- `startedAt: string`
- `finishedAt: string`
- `errorMessage: string`
- `metadata: object`

Relationships:

- Belongs to `RawItem`.
- Has many `ExtractionRunStep`.
- Has many `ExtractionReviewItem`.

Allowed source types: inherited from the RawItem source.

Allowed claim types: N/A.

Allowed evidence support types: N/A.

### ExtractionRunStep

Purpose: Records observable stage results for entity extraction, claim extraction, evidence span extraction, support classification, and contradiction detection.

Required fields:

- `id: string`
- `runId: string` (`extractionRunId` API alias)
- `stepName: string`
- `status: PipelineStepStatus`
- `inputCount: number`
- `outputCount: number`
- `errorCount: number`
- `itemsProcessed: number`
- `createdAt: string`

Optional fields:

- `message: string` (`errorMessage` API alias when the step has errors)
- `details: object` (`metadata` API alias)
- `startedAt: string`
- `finishedAt: string`

Relationships:

- Belongs to `ExtractionRun`.

Allowed source types: N/A.

Allowed claim types: N/A.

Allowed evidence support types: N/A.

### ExtractionReviewItem

Purpose: Stores reviewable AI extraction candidates before any production intelligence is persisted.

Required fields:

- `id: string`
- `runId: string` (`extractionRunId` API alias)
- `rawItemId: string`
- `reviewType: ExtractionReviewType`
- `status: ExtractionReviewStatus`
- `payload: object` (`proposedPayload` API alias)
- `createdAt: string`

Optional fields:

- `validationErrors: object[]`
- `reviewerNotes: string`
- `approvedAt: string`
- `rejectedAt: string`
- `revisedAt: string`
- `reviewedAt: string`
- `entityId: string`
- `claimId: string`
- `evidenceId: string`
- `evidenceGapId: string`
- `metadata: object`

Relationships:

- Belongs to `ExtractionRun`.
- Belongs to `RawItem`.
- May link to approved `Entity`, `Claim`, `Evidence`, or `EvidenceGap`.

Allowed source types: inherited from the RawItem source.

Allowed claim types: all `ClaimType` values, constrained by SourceUsagePolicy before review.

Allowed evidence support types: all `SupportType` values. `mentions` and `context` are not support, and secondary/community evidence cannot become primary evidence.

### ScoringRun

Purpose: Tracks deterministic Step 7 scoring recomputation for a claim, event, or all current targets.

Required fields:

- `id: string`
- `targetType: string` (`claim`, `event`, or `all`)
- `status: PipelineRunStatus`
- `claimsScored: number`
- `eventsUpdated: number`
- `createdAt: string`

Optional fields:

- `targetId: string`
- `startedAt: string`
- `finishedAt: string`
- `errorMessage: string`
- `metadata: object`

Relationships:

- Has many `ScoringRunStep`.

Allowed source types: N/A.

Allowed claim types: N/A.

Allowed evidence support types: N/A.

Status note: storage reuses `PipelineRunStatus`; API responses expose `statusAlias` values such as `success` and `partial_success`.

### ScoringRunStep

Purpose: Records observable stages for claim scoring and event aggregation.

Required fields:

- `id: string`
- `scoringRunId: string`
- `stepName: string`
- `status: PipelineStepStatus`
- `itemsProcessed: number`
- `createdAt: string`

Optional fields:

- `startedAt: string`
- `finishedAt: string`
- `errorMessage: string`
- `metadata: object`

Relationships:

- Belongs to `ScoringRun`.

Allowed source types: N/A.

Allowed claim types: N/A.

Allowed evidence support types: N/A.

### ScoreExplanation

Purpose: Persists explainable claim/event scoring output derived from stored evidence, source intelligence, community signals, contradictions, and EvidenceGaps.

Required fields:

- `id: string`
- `targetType: string` (`claim` or `event`)
- `targetId: string`
- `confidenceScore: number`
- `signalScore: number`
- `status: string`
- `componentsJson: object`
- `reasonsJson: string[]`
- `limitationsJson: string[]`
- `evidenceGapsJson: object[]`
- `createdAt: string`

Relationships:

- References a claim or event by `targetType` and `targetId`.

Allowed source types: N/A.

Allowed claim types: N/A.

Allowed evidence support types: N/A.

Step 7 scoring rules:

- Confidence components are `primarySourceScore`, `independentSourceScore`, `sourceReliabilityScore`, `evidenceDirectnessScore`, `recencyScore`, `contradictionPenalty`, and `evidenceGapPenalty`.
- Signal components are `communityVolume`, `growthRate`, `entityImportance`, `crossPlatformPresence`, `noveltyScore`, and `credibilityHint`.
- Score explanations must surface limitations for community-only support, mentions/context exclusion, source independence limits, open blocking EvidenceGaps, and contradictions whenever those conditions affect the score.

### EventCandidate

Purpose: Stores a reviewable Step 8A event candidate produced from reviewed RawItems, Claims, Evidence, Entities, source intelligence, and scoring signals.

Required fields:

- `id: string`
- `title: string`
- `status: EventStatus`
- `clusterConfidence: number`
- `sourceDiversityScore: number`
- `entityOverlapScore: number`
- `claimOverlapScore: number`
- `reviewStatus: EventCandidateReviewStatus`
- `createdAt: string`
- `updatedAt: string`

Optional fields:

- `summary: string`
- `candidateReason: string`
- `timeWindowStart: string`
- `timeWindowEnd: string`
- `metadata: object`

Relationships:

- Has many `EventCandidateItem`.

Allowed status values: `weak_signal`, `reported`, `confirmed`, `disputed`, `debunked`, `resolved`, `developing`. Candidate generation must not use candidate status as automatic production confirmation.

Allowed review status values: `pending`, `approved`, `rejected`, `needs_revision`, `merged`.

### EventCandidateItem

Purpose: Links candidate inputs to a candidate with relevance and reasoning.

Required fields:

- `id: string`
- `eventCandidateId: string`
- `rawItemId: string`
- `relevanceScore: number`
- `createdAt: string`

Optional fields:

- `claimId: string`
- `reason: string`

Relationships:

- Belongs to `EventCandidate`.
- Belongs to `RawItem`.
- May reference `Claim`.

### ClusteringRun

Purpose: Tracks Step 8A candidate generation runs and counters.

Required fields:

- `id: string`
- `status: PipelineRunStatus`
- `rawItemsProcessed: number`
- `claimsProcessed: number`
- `candidatesCreated: number`
- `createdAt: string`

Optional fields:

- `startedAt: string`
- `finishedAt: string`
- `errorMessage: string`
- `metadata: object`

Relationships:

- Has many `ClusteringRunStep`.

### ClusteringRunStep

Purpose: Records observable Step 8A clustering stages.

Required fields:

- `id: string`
- `clusteringRunId: string`
- `stepName: string`
- `status: PipelineStepStatus`
- `itemsProcessed: number`
- `createdAt: string`

Optional fields:

- `startedAt: string`
- `finishedAt: string`
- `errorMessage: string`
- `metadata: object`

Relationships:

- Belongs to `ClusteringRun`.

### TimelineItem Step 8A Field

`TimelineItem` includes optional `timelineType`, `claimId`, and `evidenceId` API fields for generated event chronology. Known generated timeline types are `first_seen`, `community_signal`, `media_report`, `official_statement`, `confirmation`, `denial`, `contradiction`, `follow_up`, `status_change`, and `evidence_gap_update`.

## Step 8B Evidence Graph Data Model

Step 8B adds MVP graph storage for structured evidence retrieval. The graph is built only from persisted structured records: `Event`, `Claim`, `Evidence`, `Source`, `Entity`, `TimelineItem`, `CommunitySignal`, `EvidenceGap`, `SourceRegistry`, `SourceRelationship`, evidence independence groups as source groups, and approved/merged candidate outputs once they have become production event/claim/item records. Raw article text and LLM guesses must not create graph edges.

### GraphNode

Purpose: Stores one graph node for a structured record.

Required fields:

- `id: string`
- `nodeType: GraphNodeType`
- `refId: string`
- `label: string`
- `createdAt: string`
- `updatedAt: string`

Optional fields:

- `properties: object`

Uniqueness: `(nodeType, refId)` is unique.

Allowed node types: `event`, `claim`, `evidence`, `source`, `entity`, `timeline_item`, `community_signal`, `evidence_gap`, `source_registry`, `source_group`.

Step 8B does not create RawItem nodes because `raw_item` is not an allowed graph node type. RawItem IDs may appear only as properties on evidence/timeline paths.

### GraphEdge

Purpose: Stores a typed relationship between graph nodes.

Required fields:

- `id: string`
- `sourceNodeId: string`
- `targetNodeId: string`
- `edgeType: GraphEdgeType`
- `weight: number`
- `confidence: number`
- `createdAt: string`
- `updatedAt: string`

Optional fields:

- `properties: object`

Uniqueness: `(sourceNodeId, targetNodeId, edgeType)` is unique.

Allowed edge types: `claim_belongs_to_event`, `claim_supported_by_evidence`, `claim_contradicted_by_evidence`, `claim_mentioned_by_evidence`, `claim_contextualized_by_evidence`, `evidence_from_source`, `evidence_from_raw_item`, `event_involves_entity`, `claim_mentions_entity`, `event_has_timeline_item`, `event_has_community_signal`, `claim_has_evidence_gap`, `source_derived_from_source`, `source_independent_of_source`, `source_has_registry`, `event_related_to_event`, `event_has_claim`.

Evidence edge semantics:

- `supports` and `primary_evidence` create `claim_supported_by_evidence`.
- `contradicts` creates `claim_contradicted_by_evidence`.
- `mentions` creates `claim_mentioned_by_evidence` and must not count as support.
- `context` and `secondary_report` create `claim_contextualized_by_evidence` and must not count as primary support.
- Community signal paths are represented but cannot confirm facts.

### GraphBuildRun

Purpose: Records each graph build run and idempotency counters.

Required fields:

- `id: string`
- `status: PipelineRunStatus`
- `nodesCreated: number`
- `edgesCreated: number`
- `createdAt: string`

Optional fields:

- `startedAt: string`
- `finishedAt: string`
- `errorMessage: string`
- `metadata: object`

### GraphRetrievalTrace

Purpose: Stores each graph retrieval request, retrieved graph IDs, structured record IDs, and trace metadata.

Required fields:

- `id: string`
- `queryType: GraphRetrievalQueryType`
- `queryPayload: object`
- `retrievedNodeIds: string[]`
- `retrievedEdgeIds: string[]`
- `evidenceIds: string[]`
- `claimIds: string[]`
- `eventIds: string[]`
- `sourceIds: string[]`
- `trace: object`
- `createdAt: string`

Allowed retrieval query types: `claim_support_check`, `contradiction_check`, `source_comparison`, `related_event_lookup`, `entity_event_history`, `evidence_gap_explanation`, `community_signal_trace`.

## Step 9 Ask AI Data Model

Step 9 adds Ask trace storage. Ask answer content is generated from retrieved structured graph/evidence context and is not stored as a source of truth.

### AskRun

Purpose: Records one Ask request, classification, outcome, graph trace linkage, scores, errors, and metadata.

Required fields:

- `id: string`
- `question: string`
- `queryType: string`
- `status: string`
- `startedAt: string`
- `confidenceScore: number`
- `signalScore: number`
- `createdAt: string`

Optional fields:

- `finishedAt: string`
- `directAnswerMode: string`
- `graphTraceId: string`
- `retrievalTraceId: string`
- `errorMessage: string`
- `metadata: object`

Allowed `directAnswerMode` values are `supported`, `disputed`, `insufficient_evidence`, `signal_only`, `mixed`, and `unsupported`.

### AskRunEvidence

Purpose: Records evidence, gap, and source-limitation usage for an Ask run, including citation validation.

Required fields:

- `id: string`
- `askRunId: string`
- `usageType: string`
- `citationValid: boolean`
- `createdAt: string`

Optional fields:

- `evidenceId: string`
- `claimId: string`
- `sourceId: string`
- `validationNotes: string`

Allowed `usageType` values are `supporting`, `contradicting`, `mentions_only`, `context`, `evidence_gap`, and `source_limitation`.

Step 9 data rules:

- Ask run evidence rows may reference no `evidenceId` for evidence gaps and source limitations.
- Supporting citation rows are valid only when the Evidence record is retrieved through a graph path, support type is `supports` or `primary_evidence`, SourceRegistry policy allows factual support, and evidence text grounds the claim.
- Mentions/context rows must not be marked valid support citations.
- Community/forum/social signal rows cannot confirm facts.
- Confidence and signal scores remain separate on Ask output and trace rows.

## Step 11 Watchlist + Personalization Data Model

Step 11 extends the existing `Watchlist` and `WatchlistItem` model. Personalization records are declared-interest and ranking records only. They must not write truth/status back to `Event`, `Claim`, `Evidence`, `EvidenceGap`, `ScoreExplanation`, or source policy records.

### WatchlistTargetType Additions

Allowed values are:

- `entity`
- `company`
- `person`
- `technology`
- `policy`
- `paper`
- `lab`
- `topic`
- `region`
- `source`
- `product`
- `model`
- `repo`
- `organization`

### WatchlistMatchMode

Allowed values:

- `exact`
- `alias`
- `semantic`
- `source`
- `entity_graph`
- `topic_keyword`

Precedence guidance: exact entity/source matches rank above alias matches; alias matches rank above graph-neighborhood matches; graph matches rank above broad keyword matches.

### WatchlistItem

Step 11 fields:

- `matchMode: WatchlistMatchMode`
- `targetEntityId: string | null`
- `targetSourceId: string | null`
- `updatedAt: string`

Legacy `entityId` and `sourceId` may remain as compatibility aliases, but Step 11 APIs expose `targetEntityId` and `targetSourceId`.

### WatchlistPreference

Purpose: Stores user-declared display preferences for a watchlist.

Required fields:

- `id: string`
- `watchlistId: string`
- `includeCommunitySignals: boolean`
- `includeDisputedClaims: boolean`
- `includeEvidenceGaps: boolean`
- `createdAt: string`
- `updatedAt: string`

Optional fields:

- `minConfidence: number`
- `minSignal: number`
- `preferredSourceTypes: SourceType[]`
- `mutedSourceTypes: SourceType[]`

Safety rule: preferences may affect ranking/filtering, but must not relabel event/claim status. Muting disputed claims or EvidenceGaps must surface a warning.

### WatchlistMatch

Purpose: Stores deterministic match records with reasons for auditability.

Required fields:

- `id: string`
- `watchlistId: string`
- `watchlistItemId: string`
- `targetType: WatchlistTargetType`
- `targetValue: string`
- `matchedObjectType: event | claim | evidence | entity | source`
- `matchedObjectId: string`
- `matchMode: WatchlistMatchMode`
- `matchScore: number`
- `matchReasons: string[]`
- `createdAt: string`
- `updatedAt: string`

Rules:

- Match score is relevance, not confidence.
- Match reasons must identify why the object matched.
- Broad keyword matches are lower precision and must not overmatch generic terms such as `AI`.

### PersonalizationAuditLog

Purpose: Records personalization read/write actions without changing evidence-backed truth state.

Required fields:

- `id: string`
- `action: string`
- `summary: string`
- `createdAt: string`
- `updatedAt: string`

Optional fields:

- `watchlistId: string`
- `metadata: object`

## Step 11.5 Data Origin Contract

`RawItem`, `Event`, `Claim`, `Evidence`, `Entity`, `CommunitySignal`, and `TimelineItem` include `dataOrigin`.

Allowed values:

- `seed`
- `fixture`
- `manual`
- `real_ingestion`
- `real_extraction`
- `review_approved`
- `imported`

Rules:

- `scripts/seed_dev_data.py` marks development seed intelligence rows as `seed`.
- Connector ingestion writes RawItems as `real_ingestion`.
- Event candidates approved from real-ingestion RawItems become `real_extraction`.
- Human-approved extraction outputs become `review_approved`.
- Staging/production intelligence queries exclude `seed` and `fixture` by default.

Additional Step 11.5 tables:

- `ingestion_dry_runs`: reserved for detailed dry-run reports.
- `real_data_trials`: stores real-data trial metric snapshots.

## Step 12A Topic-Driven Real-Data Intelligence

### TopicRun

Purpose: Represents one topic intelligence workflow run over persisted real structured records.

Required fields:

- `id: UUID`
- `userId: UUID | null`
- `topic: string`
- `normalizedTopic: string`
- `language: string`
- `status: pending | planning | discovering_sources | ingesting | extracting | scoring | clustering | building_graph | generating_report | evaluating | needs_review | completed | failed | partial_success`
- `rawItemsCount: number`
- `claimsCount: number`
- `evidenceCount: number`
- `eventsCount: number`
- `graphNodesCount: number`
- `graphEdgesCount: number`
- `createdAt: datetime`
- `updatedAt: datetime`

Optional fields:

- `startedAt: datetime`
- `finishedAt: datetime`
- `queryPlanId: UUID`
- `sourcePlanId: UUID`
- `finalReportId: UUID`
- `errorMessage: string`
- `metadata: object`

Rules:

- Topic runs never fabricate user-facing records.
- Seed and fixture records are excluded from graph and report outputs.
- Live ingestion/extraction requires configured connectors and policy-approved sources; otherwise runs use stored structured records only.

### QueryPlan

Purpose: Captures deterministic topic expansion and retrieval boundaries.

Required fields:

- `id: UUID`
- `topicRunId: UUID`
- `originalQuery: string`
- `normalizedQuery: string`
- `expandedQueries: string[]`
- `languageVariants: string[]`
- `entityHints: string[]`
- `topicCategory: string`
- `createdAt: datetime`
- `metadata: object`

Rules:

- The query planner expands `具身智能` to include `embodied intelligence`, `embodied AI`, `robotics foundation models`, `vision-language-action models`, `robot learning`, `sim-to-real robotics`, and `humanoid robot AI`.
- Expanded queries are retrieval hints only and must not be treated as evidence.

### SourcePlan

Purpose: Records SourceRegistry and SourceUsagePolicy decisions for candidate sources in a topic run.

Required fields:

- `id: UUID`
- `topicRunId: UUID`
- `allowedSourceIds: UUID[]`
- `blockedSourceIds: UUID[]`
- `sourceTypes: SourceType[]`
- `policyReasons: object`
- `createdAt: datetime`
- `metadata: object`

Rules:

- Missing SourceRegistry, prohibited ToS risk, and non-fetchable ingestion methods are recorded in `blockedSourceIds` and `policyReasons`.

### TopicRunRawItem

Purpose: Binds a TopicRun to real-ingestion RawItems.

Required fields:

- `id: UUID`
- `topicRunId: UUID`
- `rawItemId: UUID`
- `relevanceScore: number`
- `discoveryQuery: string`
- `sourceId: UUID`
- `createdAt: datetime`

Rules:

- Bound RawItems must have `dataOrigin=real_ingestion`.
- Seed and fixture RawItems must not be bound to user-facing topic runs.

### TopicRunEvent

Purpose: Binds a TopicRun to topic-relevant Events.

Required fields:

- `id: UUID`
- `topicRunId: UUID`
- `eventId: UUID`
- `relevanceScore: number`
- `reason: string`
- `createdAt: datetime`

### TopicRunClaim

Purpose: Binds a TopicRun to topic-relevant Claims.

Required fields:

- `id: UUID`
- `topicRunId: UUID`
- `claimId: UUID`
- `relevanceScore: number`
- `reason: string`
- `createdAt: datetime`

Rules:

- Bound events and claims require non-seed lineage and must not upgrade community signals into facts.

### IntelligenceReport

Purpose: Stores a topic report assembled only from TopicRun-bound Events/Claims/RawItems, Evidence records, graph paths, and source policy decisions.

Required fields:

- `id: UUID`
- `topicRunId: UUID`
- `title: string`
- `executiveSummary: string`
- `confirmedFindings: object[]`
- `reportedClaims: object[]`
- `communitySignals: object[]`
- `disputedPoints: object[]`
- `evidenceGaps: object[]`
- `keyEntities: object[]`
- `timelineSummary: object[]`
- `graphSummary: object`
- `sourceSummary: object[]`
- `confidenceSummary: object`
- `signalSummary: object`
- `limitations: string[]`
- `citations: object[]`
- `createdAt: datetime`
- `metadata: object`

Rules:

- Citations must reference Evidence records.
- Report sections must label community signals as signal-only and show EvidenceGaps.
- Seed and fixture data must not appear in report output.

### TopicGraphView

Purpose: Stores the graph projection for a topic run.

Required fields:

- `id: UUID`
- `topicRunId: UUID`
- `graphBuildRunId: UUID`
- `nodesJson: object[]`
- `edgesJson: object[]`
- `layoutJson: object`
- `createdAt: datetime`

Rules:

- Graph nodes and edges are generated from TopicRunRawItem, TopicRunEvent, TopicRunClaim, Evidence, Source, Entity, EvidenceGap, CommunitySignal, and persisted graph records, not LLM-only guesses.
