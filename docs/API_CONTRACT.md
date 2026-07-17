# API Contract

## General Rules

Base path: `/api`.

All responses are JSON. Timestamps are ISO 8601 strings. IDs are stable strings. Pagination uses `limit` and `cursor` where applicable.

Standard error shape:

```json
{
  "error": {
    "code": "string",
    "message": "string",
    "details": {}
  }
}
```

Common status codes:

- `200` success.
- `201` created.
- `202` accepted for async jobs.
- `400` invalid request.
- `401` unauthenticated when auth exists.
- `403` unauthorized when auth exists.
- `404` not found.
- `409` conflict.
- `422` validation error.
- `500` server error.

## Shared Response Shapes

### EventSummary

```json
{
  "id": "evt_123",
  "title": "string",
  "summary": "string",
  "status": "developing",
  "importanceScore": 0,
  "confidenceScore": 0,
  "signalScore": 0,
  "claimCount": 0,
  "evidenceCount": 0,
  "contradictionCount": 0,
  "sourceCount": 0,
  "entityIds": ["ent_123"],
  "firstSeenAt": "2026-01-01T00:00:00Z",
  "lastUpdatedAt": "2026-01-01T00:00:00Z"
}
```

### Claim

```json
{
  "id": "clm_123",
  "eventId": "evt_123",
  "text": "string",
  "claimType": "reported_claim",
  "status": "supported",
  "confidenceScore": 0,
  "evidenceCount": 0,
  "contradictionCount": 0,
  "uncertainty": "string",
  "createdAt": "2026-01-01T00:00:00Z",
  "updatedAt": "2026-01-01T00:00:00Z"
}
```

### Evidence

```json
{
  "id": "evd_123",
  "claimId": "clm_123",
  "sourceId": "src_123",
  "url": "https://example.com",
  "title": "string",
  "evidenceText": "string",
  "supportType": "supports",
  "sourceReliabilityScore": 0,
  "extractedAt": "2026-01-01T00:00:00Z"
}
```

### Source

```json
{
  "id": "src_123",
  "name": "string",
  "url": "https://example.com",
  "sourceType": "official",
  "reliabilityScore": 0,
  "domainExpertise": ["AI"],
  "createdAt": "2026-01-01T00:00:00Z",
  "updatedAt": "2026-01-01T00:00:00Z"
}
```

## Events

### GET /api/events

Purpose: List events for dashboards and watch views.

Request params:

- `status?: EventStatus`
- `sourceType?: SourceType`
- `entityId?: string`
- `q?: string`
- `limit?: number`
- `cursor?: string`

Response `200`:

```json
{
  "items": [],
  "nextCursor": null
}
```

Errors: standard error shape with `400`, `422`, or `500`.

## Intelligence Graph

### GET /api/intelligence/graph

Purpose: Build a goal-driven evidence relationship graph from persisted records. The graph may include the user's goal, matched events, claims, evidence, sources, raw items, entities, and evidence gaps. It does not create autonomous GraphRAG inferences; every edge must describe an existing stored relationship or a direct text match against the requested goal.

Request params:

- `goal: string`
- `limit?: number`

Response `200`:

```json
{
  "goal": "string",
  "summary": {
    "matchedEvents": 0,
    "matchedClaims": 0,
    "matchedRawItems": 0,
    "matchedSources": 0,
    "relationshipCount": 0,
    "limitations": []
  },
  "nodes": [
    {
      "id": "event:uuid",
      "nodeType": "event",
      "label": "string",
      "refId": "uuid",
      "description": "string",
      "status": "reported",
      "score": 0,
      "sourceType": null,
      "url": null,
      "metadata": {}
    }
  ],
  "edges": [
    {
      "id": "string",
      "source": "goal",
      "target": "event:uuid",
      "edgeType": "goal_matches_event",
      "label": "matches event",
      "strength": 0.95,
      "explanation": "string"
    }
  ],
  "suggestedQuestions": []
}
```

Errors: standard error shape with `422` or `500`.

### GET /api/events/:id

Purpose: Fetch a full event read model.

Request params: `id`.

Response `200`:

```json
{
  "event": {},
  "claimsByType": {
    "verified_fact": [],
    "reported_claim": [],
    "community_signal": [],
    "opinion": [],
    "inference": [],
    "prediction": [],
    "disputed_claim": []
  },
  "sources": [],
  "entities": [],
  "timeline": []
}
```

Errors: `404` when missing; standard error shape.

### GET /api/events/:id/claims

Purpose: List claims for an event.

Request params:

- `id`
- `claimType?: ClaimType`
- `status?: ClaimStatus`

Response `200`:

```json
{
  "items": []
}
```

Errors: `404`, `422`, `500`.

### GET /api/events/:id/evidence

Purpose: List evidence connected to all claims for an event.

Request params:

- `id`
- `supportType?: SupportType`

Response `200`:

```json
{
  "items": []
}
```

Errors: `404`, `422`, `500`.

### GET /api/events/:id/timeline

Purpose: List event timeline items.

Request params: `id`.

Response `200`:

```json
{
  "items": [
    {
      "id": "tli_123",
      "eventId": "evt_123",
      "happenedAt": "2026-01-01T00:00:00Z",
      "description": "string",
      "sourceId": "src_123",
      "claimId": "clm_123",
      "evidenceId": "evd_123",
      "confidenceScore": 0
    }
  ]
}
```

Errors: `404`, `500`.

### GET /api/events/:id/related

Purpose: List related events based on shared entities, claims, or evidence graph relationships.

Request params:

- `id`
- `limit?: number`

Response `200`:

```json
{
  "items": [
    {
      "event": {},
      "relationshipType": "shared_entity",
      "score": 0,
      "reason": "string"
    }
  ]
}
```

Errors: `404`, `422`, `500`.

## Claims

### GET /api/claims/:id

Purpose: Fetch one claim with status, uncertainty, and summary counts.

Request params: `id`.

Response `200`:

```json
{
  "claim": {},
  "event": {},
  "sources": []
}
```

Errors: `404`, `500`.

### GET /api/claims/:id/evidence

Purpose: List evidence for a claim, including support and contradiction records.

Request params:

- `id`
- `supportType?: SupportType`

Response `200`:

```json
{
  "items": []
}
```

Errors: `404`, `422`, `500`.

### GET /api/claims/search?q=

Purpose: Search claims by text and filters.

Request params:

- `q: string`
- `claimType?: ClaimType`
- `status?: ClaimStatus`
- `sourceType?: SourceType`
- `limit?: number`

Response `200`:

```json
{
  "items": [
    {
      "claim": {},
      "event": {},
      "score": 0
    }
  ]
}
```

Errors: `400` when `q` is missing; `422`, `500`.

## Evidence

### GET /api/evidence/:id

Purpose: Fetch one evidence item with source and claim context.

Request params: `id`.

Response `200`:

```json
{
  "evidence": {},
  "claim": {},
  "source": {}
}
```

Errors: `404`, `500`.

### GET /api/evidence?claimId=

Purpose: List evidence filtered by claim.

Request params:

- `claimId: string`
- `supportType?: SupportType`

Response `200`:

```json
{
  "items": []
}
```

Errors: `400` when `claimId` is missing; `422`, `500`.

## Sources

### GET /api/sources

Purpose: List configured sources.

Request params:

- `sourceType?: SourceType`
- `limit?: number`
- `cursor?: string`

Response `200`:

```json
{
  "items": [],
  "nextCursor": null
}
```

Errors: `422`, `500`.

### GET /api/sources/:id

Purpose: Fetch one source.

Request params: `id`.

Response `200`:

```json
{
  "source": {}
}
```

Errors: `404`, `500`.

### POST /api/sources

Purpose: Create a source configuration.

Request body:

```json
{
  "name": "string",
  "url": "https://example.com",
  "sourceType": "official",
  "reliabilityScore": 0,
  "domainExpertise": ["AI"]
}
```

Response `201`:

```json
{
  "source": {}
}
```

Errors: `400`, `409`, `422`, `500`.

### PATCH /api/sources/:id

Purpose: Update a source configuration.

Request params: `id`.

Request body: partial source fields.

Response `200`:

```json
{
  "source": {}
}
```

Errors: `404`, `409`, `422`, `500`.

## Ask

### POST /api/ask

Purpose: Answer a supported evidence question using retrieved graph-connected claims, evidence, sources, source policy, evidence gaps, score context, timeline context, and validated citations.

Request body:

```json
{
  "question": "string",
  "filters": {
    "sourceTypes": ["official", "news"],
    "claimTypes": ["verified_fact", "reported_claim"],
    "eventId": "uuid",
    "claimId": "uuid"
  }
}
```

Response `200`:

```json
{
  "answer": "string",
  "directAnswer": "supported",
  "confidenceScore": 88,
  "confidenceBand": "high",
  "signalScore": 40,
  "signalBand": "medium",
  "claims": [],
  "supportingEvidence": [],
  "contradictingEvidence": [],
  "evidenceGaps": [],
  "sourceLimitations": [],
  "uncertainties": [],
  "citations": [
    {
      "claimId": "clm_123",
      "evidenceId": "evd_123",
      "sourceId": "src_123",
      "supportType": "primary_evidence",
      "url": "https://example.com"
    }
  ],
  "graphTraceId": "uuid",
  "retrievalTraceId": "uuid"
}
```

Errors:

- `400` invalid question.
- `422` invalid filters.
- `500` server error.

Contract rule: material answers without citations are invalid.

## Admin Pipeline

### POST /api/admin/jobs/fetch-sources

Purpose: Run the Step 5 source-aware ingestion job synchronously for registered, policy-allowed sources.

Request body:

```json
{
  "sourceIds": ["src_123"],
  "limitPerSource": 10,
  "dryRun": false
}
```

Response `200`:

```json
{
  "pipelineRun": {
    "id": "run_123",
    "jobType": "fetch_sources",
    "status": "succeeded",
    "sourceCount": 1,
    "fetchedCount": 5,
    "insertedCount": 5,
    "duplicateCount": 0,
    "skippedCount": 0,
    "failedCount": 0,
    "steps": []
  }
}
```

Rules:

- Sources without `SourceRegistry` are skipped and logged.
- Sources with `tosRiskLevel=prohibited` are skipped and logged.
- Real RawItem writes require `REAL_INGESTION_ENABLED=true`; otherwise the request fails with `403 REAL_INGESTION_DISABLED` and records a failed pipeline run.
- `dryRun=true` evaluates source policy, fetch, normalization, duplicate checks, and reporting without writing RawItems.
- Community/forum/social sources may produce RawItems for signal review only; they cannot confirm facts.
- The job must not create claims, evidence, confirmed events, confidence scores, Ask AI answers, or GraphRAG data.

Errors: `400`, `403`, `422`, `500`.

### POST /api/admin/jobs/fetch-sources/dry-run

Purpose: Run source ingestion as a dry-run and persist only pipeline run/step reporting.

Request body: same as `fetch-sources`; `dryRun` is forced to `true`.

Response `200`: same `PipelineRunResponse`; `pipelineRun.parameters.dryRun` is `true` and normalize steps include `wouldInsertCount`.

### GET /api/admin/ingestion/dry-runs

Purpose: List stored ingestion dry-run reports.

### GET /api/admin/ingestion/dry-runs/:id

Purpose: Fetch one stored ingestion dry-run report.

### POST /api/admin/jobs/cluster-events

Purpose: Start event clustering over normalized raw items.

Request body:

```json
{
  "rawItemIds": ["raw_123"],
  "since": "2026-01-01T00:00:00Z"
}
```

Response `202`:

```json
{
  "jobId": "job_123",
  "status": "queued"
}
```

Errors: `400`, `422`, `500`.

### POST /api/admin/jobs/extract-claims

Purpose: Start claim extraction for raw items or events.

Request body:

```json
{
  "eventIds": ["evt_123"],
  "rawItemIds": ["raw_123"]
}
```

Response `202`:

```json
{
  "jobId": "job_123",
  "status": "queued"
}
```

Errors: `400`, `422`, `500`.

### GET /api/admin/jobs/:id

Purpose: Fetch pipeline job status and step-level observability.

Request params: `id`.

Response `200`:

```json
{
  "pipelineRun": {
    "id": "run_123",
    "jobType": "fetch_sources",
    "status": "running",
    "createdAt": "2026-01-01T00:00:00Z",
    "startedAt": "2026-01-01T00:00:00Z",
    "finishedAt": null,
    "sourceCount": 3,
    "fetchedCount": 10,
    "insertedCount": 8,
    "duplicateCount": 2,
    "skippedCount": 1,
    "failedCount": 0,
    "steps": []
  }
}
```

### GET /api/admin/pipeline-runs

Purpose: List pipeline runs for admin observability.

Response `200`:

```json
{
  "items": [],
  "limit": 20,
  "offset": 0,
  "total": 0
}
```

### GET /api/admin/pipeline-runs/:id

Purpose: Fetch a pipeline run by ID.

Response `200`: same `pipelineRun` shape as `GET /api/admin/jobs/:id`.

### GET /api/admin/raw-items

Purpose: List normalized pre-claim RawItems for admin review.

Request params:

- `reviewStatus?: RawItemReviewStatus`
- `dataOrigin?: DataOrigin`
- `sourceType?: SourceType`
- `sourceId?: string`
- `limit?: number`
- `offset?: number`

Response `200`:

```json
{
  "items": [],
  "limit": 20,
  "offset": 0,
  "total": 0
}
```

### GET /api/admin/raw-items/:id

Purpose: Fetch one normalized RawItem with source provenance and review status.

Response `200`:

```json
{
  "rawItem": {
    "id": "raw_123",
    "sourceId": "src_123",
    "sourceType": "news",
    "url": "https://example.com/item",
    "canonicalUrl": "https://example.com/item",
    "title": "string",
    "rawHash": "string",
    "contentHash": "string",
    "reviewStatus": "pending",
    "dataOrigin": "real_ingestion",
    "pipelineRunId": "run_123",
    "ingestionMetadata": {},
    "adminMetadata": {},
    "source": {}
  }
}
```

### PATCH /api/admin/raw-items/:id

Purpose: Update review metadata or normalized text fields.

### POST /api/admin/raw-items/:id/ignore

Purpose: Mark a RawItem ignored without deleting provenance.

### POST /api/admin/raw-items/:id/create-event-candidate

Purpose: Create a manual reported event candidate from a RawItem. This must not create a confirmed event, claim, evidence, or score.

### POST /api/admin/raw-items/:id/attach-to-event

Purpose: Attach a RawItem to an existing event through `EventItem` without creating claims or evidence.

### GET /api/admin/raw-items/:id/duplicates

Purpose: Return exact and similar-title duplicate candidates for admin review.

Errors: `404`, `500`.

## Admin Evaluation

### POST /api/admin/evaluation/runs

Purpose: Generate real-record samples and evaluate them synchronously with Step 10 automated evaluators.

Request body:

```json
{
  "runType": "full",
  "sampleLimit": 20
}
```

Response `200`:

```json
{
  "evaluationRun": {
    "id": "uuid",
    "runType": "full",
    "status": "succeeded",
    "samplesCreated": 10,
    "samplesEvaluated": 10,
    "passCount": 10,
    "failCount": 0
  }
}
```

### GET /api/admin/evaluation/runs

Purpose: List evaluation runs.

Response `200`: `{ "items": [], "limit": 20, "offset": 0, "total": 0 }`.

### GET /api/admin/evaluation/runs/:id

Purpose: Fetch one evaluation run.

Errors: `404` when missing.

### POST /api/admin/evaluation/samples/generate

Purpose: Create pending evaluation samples from real persisted records only. Empty datasets return no samples plus an explanation.

Request body:

```json
{
  "sampleTypes": ["ask_answer", "graph_retrieval"],
  "limit": 20
}
```

Response `200`: `{ "items": [], "explanation": "string" }`.

### GET /api/admin/evaluation/samples

Purpose: List evaluation samples.

### GET /api/admin/evaluation/samples/:id

Purpose: Fetch one evaluation sample.

### PATCH /api/admin/evaluation/samples/:id

Purpose: Update sample status, assignee, or metadata.

### POST /api/admin/evaluation/samples/:id/review

Purpose: Store a manual review result for an evaluation sample.

Request body:

```json
{
  "status": "reviewed",
  "metricName": "manual_review",
  "score": 1,
  "passed": true,
  "notes": "string",
  "metadata": {}
}
```

### GET /api/admin/evaluation/results

Purpose: List evaluation results.

### GET /api/admin/evaluation/results/:id

Purpose: Fetch one evaluation result.

### GET /api/admin/evaluation/metrics

Purpose: Return the Step 10 metric catalog with current result counts.

### GET /api/admin/evaluation/metrics/summary

Purpose: Return metric rollups and MVP thresholds.

## Admin QA

### GET /api/admin/qa/findings

Purpose: List QA findings from automated evaluators or QA audits.

### GET /api/admin/qa/findings/:id

Purpose: Fetch one QA finding.

### PATCH /api/admin/qa/findings/:id

Purpose: Resolve or ignore a QA finding with notes.

### POST /api/admin/qa/audit

Purpose: Run the Step 10 production-path QA audit for placeholder/fake implementation markers, direct LLM boundary violations, Ask generation without retrieval context markers, fake graph/citation markers, confidence/signal mixing markers, mentions-as-support risk, and community-signal fact-boundary risk.

Rules:

- Evaluation APIs must not create fake samples or fake citations.
- Automated evaluators may create `QAFinding` records for invalid citations, unsupported Ask answers, source policy violations, graph path invalidity, scoring errors, and community signal as fact.
- Manual review results are stored separately from automated results.

## Source Intelligence

### GET /api/source-registry

Purpose: List source registry policy records.

Response `200`:

```json
{
  "items": [],
  "limit": 20,
  "offset": 0,
  "total": 0
}
```

### GET /api/source-registry/:id

Purpose: Fetch one source registry record.

Response `200`:

```json
{
  "registry": {}
}
```

Errors: `404`, `500`.

### GET /api/sources/:id/registry

Purpose: Fetch registry policy for a source.

Response `200`: same as `GET /api/source-registry/:id`.

Errors: `404`, `500`.

### POST /api/sources/:id/registry

Purpose: Create registry policy for a source.

Validation rules: community, forum, and social sources cannot confirm facts or allow `confirmed` as max claim status. News sources cannot directly allow confirmed status. Prohibited ToS sources cannot be used for ingestion.

Response `201`:

```json
{
  "registry": {}
}
```

Errors: `404`, `409`, `422`, `500`.

### PATCH /api/source-registry/:id

Purpose: Update registry policy with the same validation rules.

Response `200`:

```json
{
  "registry": {}
}
```

### GET /api/source-usage-policies

Purpose: List default source usage policy templates by source type.

Response `200`:

```json
{
  "items": []
}
```

### GET /api/source-usage-policies/:sourceType

Purpose: Fetch one source usage policy template.

Response `200`:

```json
{
  "policy": {}
}
```

### POST /api/source-usage-policies/evaluate

Purpose: Evaluate whether a source can be used for a claim/evidence context.

Request body:

```json
{
  "sourceId": "src_123",
  "claimId": "clm_123",
  "evidenceId": "evd_123",
  "claimContext": {
    "domain": "AI policy",
    "subject": "Example Company"
  }
}
```

Response `200`:

```json
{
  "sourceId": "src_123",
  "claimId": "clm_123",
  "evidenceId": "evd_123",
  "canConfirmClaim": false,
  "canGenerateSignal": true,
  "maxClaimStatusAllowed": "supported",
  "requiresCorroboration": true,
  "allowed": false,
  "violations": [],
  "notes": []
}
```

### GET /api/sources/:id/relationships

Purpose: List source independence relationships for a source.

### POST /api/source-relationships

Purpose: Create a source independence relationship.

### GET /api/claims/:id/independence

Purpose: Fetch evidence independence groups for a claim.

### POST /api/claims/:id/recompute-independence

Purpose: Recompute evidence independence groups for a claim from evidence/source relationships.

### GET /api/claims/:id/evidence-gaps

Purpose: List evidence gaps for a claim.

### POST /api/claims/:id/evidence-gaps

Purpose: Create an evidence gap for a claim.

### PATCH /api/evidence-gaps/:id

Purpose: Update or resolve an evidence gap.

### GET /api/sources/:id/reliability-ledger

Purpose: List historical reliability ledger entries for a source.

### POST /api/sources/:id/reliability-ledger

Purpose: Add a domain-specific reliability ledger entry without overwriting history.

### GET /api/sources/:id/reliability-summary

Purpose: Return domain-specific reliability aggregates and the current source reliability summary.

### GET /api/events/:id/source-conflict-matrix

Purpose: Return claim versus source-group evidence classifications for an event.

Response `200`:

```json
{
  "eventId": "evt_123",
  "claims": [],
  "sourceGroups": [],
  "matrix": []
}
```

Rules:

- `mentions` must not be treated as `supports`.
- Contradictions must be visible.
- `no_evidence` cells must be explicit.
- Source groups derived from the same root source must not count as independent confirmations.

## Step 3 Backend API Status

Implemented in `backend/app/api/` and `backend/app/services/`:

- `GET /api/events`
- `GET /api/events/{id}`
- `GET /api/events/{id}/claims`
- `GET /api/events/{id}/evidence`
- `GET /api/events/{id}/timeline`
- `GET /api/events/{id}/related`
- `GET /api/claims/{id}`
- `GET /api/claims/{id}/evidence`
- `GET /api/claims/search`
- `GET /api/evidence/{id}`
- `GET /api/evidence?claimId=...`
- `GET /api/sources`
- `GET /api/sources/{id}`
- `POST /api/sources`
- `PATCH /api/sources/{id}`

Step 5 implemented admin ingestion/review endpoints:

- `POST /api/admin/jobs/fetch-sources`
- `POST /api/admin/jobs/fetch-sources/dry-run`
- `GET /api/admin/jobs/{id}`
- `GET /api/admin/pipeline-runs`
- `GET /api/admin/pipeline-runs/{id}`
- `GET /api/admin/ingestion/dry-runs`
- `GET /api/admin/ingestion/dry-runs/{id}`
- `GET /api/admin/raw-items`
- `GET /api/admin/raw-items/{id}`
- `PATCH /api/admin/raw-items/{id}`
- `POST /api/admin/raw-items/{id}/ignore`
- `POST /api/admin/raw-items/{id}/create-event-candidate`
- `POST /api/admin/raw-items/{id}/attach-to-event`
- `GET /api/admin/raw-items/{id}/duplicates`

Step 6 implemented admin extraction/review endpoints:

- `POST /api/admin/raw-items/{id}/run-extraction`
- `GET /api/admin/extraction-runs`
- `GET /api/admin/extraction-runs/{id}`
- `GET /api/admin/extraction-runs/{id}/results`
- `GET /api/admin/extraction-review-items`
- `GET /api/admin/extraction-review-items/{id}`
- `POST /api/admin/extraction-review-items/{id}/approve`
- `POST /api/admin/extraction-review-items/{id}/reject`
- `POST /api/admin/extraction-review-items/{id}/request-revision`
- `GET /api/admin/raw-items/{id}/extraction-status`
- `GET /api/admin/raw-items/{id}/extracted-claims`

Step 6 rules:

- Extraction run endpoints expose provider/model metadata, status, step logs, counters, and review candidates. Responses include canonical Step 6 aliases such as `entitiesExtracted`, `claimsExtracted`, `evidenceItemsExtracted`, `contradictionsDetected`, and `rejectedItems`; legacy storage counters `inputCount`, `outputCount`, and `errorCount` remain available.
- Extraction run step responses include `extractionRunId`, `itemsProcessed`, `errorMessage`, and `metadata` aliases mapped from the persisted run-step fields.
- Review item responses include `extractionRunId`, `proposedPayload`, and `reviewedAt` aliases mapped from persisted `runId`, `payload`, and approval/rejection/revision timestamps.
- Extraction review candidates are not production intelligence while `pending`, `rejected`, or `needs_revision`.
- Claim approval requires an event association from the RawItem; extraction must not perform full event clustering or create confirmed events.
- Evidence-link approval requires a matching approved claim candidate and persists `Evidence` with `claimId`, `sourceId`, `rawItemId`, URL, span text, and explicit `supportType`.
- Entity approval resolves case-insensitively and links to an associated event when one exists.
- Contradiction approval creates safe review metadata/evidence-gap state and must not automatically mark a claim false.
- When no LLMProvider is configured, `run-extraction` returns an explicit configuration error rather than fake extraction output.

Step 7 implemented scoring endpoints:

- `POST /api/admin/scoring/claims/{id}/recompute`
- `POST /api/admin/scoring/events/{id}/recompute`
- `POST /api/admin/scoring/recompute-all`
- `GET /api/claims/{id}/score`
- `GET /api/claims/{id}/score-explanation`
- `GET /api/events/{id}/score`
- `GET /api/events/{id}/score-explanation`
- `GET /api/admin/scoring-runs`
- `GET /api/admin/scoring-runs/{id}`
- `GET /api/admin/low-confidence-high-signal`
- `GET /api/admin/disputed-claims`
- `GET /api/admin/claims-with-open-evidence-gaps`

Step 7 score explanation shape:

```json
{
  "scoreExplanation": {
    "targetType": "claim",
    "targetId": "uuid",
    "claimId": "uuid",
    "eventId": null,
    "confidenceScore": 0,
    "confidenceBand": "very_low",
    "signalScore": 0,
    "signalBand": "low",
    "status": "unverified",
    "components": {
      "primarySourceScore": 0,
      "independentSourceScore": 0,
      "sourceReliabilityScore": 0,
      "evidenceDirectnessScore": 0,
      "recencyScore": 0,
      "contradictionPenalty": 0,
      "evidenceGapPenalty": 0,
      "communityVolume": 0,
      "growthRate": 0,
      "entityImportance": 0,
      "crossPlatformPresence": 0,
      "noveltyScore": 0,
      "credibilityHint": 0
    },
    "reasons": [],
    "limitations": [],
    "evidenceGaps": [],
    "createdAt": "2026-01-01T00:00:00Z"
  }
}
```

Step 7 rules:

- Score endpoints return stored explanations derived from persisted claims/evidence/source intelligence/community signals/EvidenceGaps. They do not fabricate explanations.
- Admin recompute endpoints persist claim/event score explanations and update claim/event score fields.
- Scoring run responses include persisted `status` plus `statusAlias`; existing storage values map `succeeded` to `success` and `partial` to `partial_success`.
- Low-confidence/high-signal admin visibility uses stored score explanations where `confidenceScore < 45` and `signalScore >= 65`.

Step 8A implemented clustering, timeline, lifecycle, and related-event endpoints:

- `POST /api/admin/event-candidates/generate`
- `GET /api/admin/event-candidates`
- `GET /api/admin/event-candidates/{id}`
- `POST /api/admin/event-candidates/{id}/approve`
- `POST /api/admin/event-candidates/{id}/reject`
- `POST /api/admin/event-candidates/{id}/merge-into-event`
- `POST /api/admin/clustering/run`
- `GET /api/admin/clustering/runs`
- `GET /api/admin/clustering/runs/{id}`
- `POST /api/admin/events/{id}/rebuild-timeline`
- `GET /api/events/{id}/timeline`
- `GET /api/events/{id}/related`
- `POST /api/admin/events/{id}/recompute-lifecycle`
- `GET /api/events/{id}/lifecycle`

Step 8A rules:

- Event candidate generation returns persisted clustering-run observability and reviewable candidates. It does not return fake clustering output.
- Candidate review status values are `pending`, `approved`, `rejected`, `needs_revision`, and `merged`.
- Approving a candidate creates a production Event and attaches candidate RawItems/Claims/Entities. Rejecting a candidate creates no production Event.
- Merging a candidate into an existing Event is guarded and may return `409 UNSAFE_EVENT_MERGE`.
- Event timelines expose `timelineType`, `claimId`, and `evidenceId` when available.
- Lifecycle endpoints return deterministic status, reasons, and limitations. Signal alone never produces `confirmed`.

Step 8B implemented MVP evidence graph endpoints:

- `POST /api/admin/graph/build`
- `GET /api/admin/graph/build-runs`
- `GET /api/admin/graph/build-runs/{id}`
- `GET /api/graph/events/{id}`
- `GET /api/graph/claims/{id}`
- `GET /api/graph/entities/{id}`
- `GET /api/graph/sources/{id}`
- `GET /api/graph/events/{id}/neighborhood`
- `GET /api/graph/claims/{id}/evidence-paths`
- `GET /api/graph/entities/{id}/event-history`
- `POST /api/graph/retrieve`
- `GET /api/graph/retrieval-traces/{id}`

`POST /api/graph/retrieve` request shape:

```json
{
  "queryType": "claim_support_check",
  "queryPayload": {
    "claimId": "uuid"
  }
}
```

Allowed `queryType` values are `claim_support_check`, `contradiction_check`, `source_comparison`, `related_event_lookup`, `entity_event_history`, `evidence_gap_explanation`, and `community_signal_trace`.

Graph retrieval response shape:

```json
{
  "queryType": "claim_support_check",
  "queryPayload": {},
  "nodes": [],
  "edges": [],
  "evidencePaths": [],
  "sourcePaths": [],
  "limitations": [],
  "traceId": "uuid"
}
```

Step 8B rules:

- Graph build endpoints create or update graph nodes/edges from persisted structured records only.
- Graph build is idempotent: duplicate nodes for the same `(nodeType, refId)` and duplicate edges for the same `(sourceNodeId, targetNodeId, edgeType)` are forbidden.
- Retrieval endpoints return stored graph nodes, graph edges, path payloads, limitations, and a persisted retrieval trace.
- `claim_support_check` returns support and primary-evidence paths only; mentions and context do not appear as support.
- `contradiction_check` returns stored contradiction paths.
- `source_comparison` returns stored source relationship and source registry paths.
- `community_signal_trace` returns community signal paths with the limitation that community signals cannot confirm facts.
- Graph context building is backend service behavior only in Step 8B; it prepares future Ask AI context but does not generate final answers.
- Step 8B is not full GraphRAG and does not infer unsupported relationships from raw article text or LLM output.

Step 9 implemented Ask AI endpoints:

- `POST /api/ask`
- `GET /api/admin/ask-runs`
- `GET /api/admin/ask-runs/{id}`
- `GET /api/admin/ask-runs/{id}/evidence`

`POST /api/ask` request shape:

```json
{
  "question": "Is this claim supported?",
  "filters": {
    "sourceTypes": ["official"],
    "evidenceLevels": ["official_statement"],
    "claimStatus": ["confirmed"],
    "claimTypes": ["verified_fact"],
    "entity": "Acme AI",
    "eventId": "uuid",
    "claimId": "uuid",
    "sourceId": "uuid",
    "dateFrom": "2026-06-01T00:00:00Z",
    "dateTo": "2026-06-05T00:00:00Z",
    "minConfidence": 65,
    "minSignal": 20,
    "includeCommunitySignals": true,
    "includeDisputed": true,
    "requirePrimaryEvidence": false,
    "requireIndependentSources": false
  }
}
```

Supported Ask query types are `claim_support_check`, `contradiction_check`, `source_comparison`, `related_event_lookup`, `entity_event_history`, `evidence_gap_explanation`, `community_signal_trace`, `event_summary_with_evidence`, `confidence_explanation`, and `signal_explanation`. Unsupported/safe response categories are `unsupported_prediction`, `financial_advice`, `medical_advice`, `legal_conclusion`, `personal_judgment`, `unsupported_fact_claim`, and `raw_speculation`.

Ask response shape:

```json
{
  "answer": "Direct Answer\n...",
  "directAnswer": "supported",
  "confidenceScore": 88,
  "confidenceBand": "high",
  "signalScore": 76,
  "signalBand": "medium_high",
  "claims": [],
  "supportingEvidence": [],
  "contradictingEvidence": [],
  "evidenceGaps": [],
  "sourceLimitations": [],
  "uncertainties": [],
  "citations": [],
  "graphTraceId": "uuid",
  "retrievalTraceId": "uuid"
}
```

Step 9 Ask rules:

- Ask answers only from retrieved graph-connected Claims, Evidence, Sources, SourceRegistry policy, EvidenceGaps, source relationship/independence notes, score explanations, timeline rows, and graph paths.
- Accepted filters affect retrieval and citation context; they are not ignored.
- Mentions-only and context evidence are returned separately and cannot support direct factual answers.
- Community signal paths are signal-only unless the answer is about existence of discussion.
- Citations are valid only when tied to retrieved Evidence or its connected Source, included in the retrieved graph path, policy-valid for support, and grounded by evidence text.
- No valid supporting citation for a support question returns `insufficient_evidence`; this is a correct response, not an API failure.
- Unsupported prediction, financial, medical, legal, personal judgment, unsupported fact claim, and raw speculation questions return safe unsupported responses with no citations.
- Ask responses include natural-language sections for Direct Answer, Evidence Supported Claims, Contradicting or Limiting Evidence, Evidence Gaps / Uncertainty, Confidence / Signal Note, Sources, and Community Signals when relevant.
- Ask run admin endpoints expose persisted run status, direct answer mode, scores, graph/retrieval trace IDs, metadata, and evidence validation records.

Future-phase endpoints intentionally return `501 Not Implemented`:

- `POST /api/admin/jobs/cluster-events`
- `POST /api/admin/jobs/extract-claims`

The Step 3 API test command is:

```bash
cd backend
../.venv/bin/python -m pytest
```

Known limitations:

- Step 9 implements deterministic graph-grounded Ask AI. Full autonomous GraphRAG, background job queueing, and frontend Ask UI are not implemented.
- Related events are limited to shared entity relationships.
- `GET /api/evidence` requires `claimId` and returns `400` when it is absent.

## Step 4A Source Intelligence API Status

Implemented in `backend/app/api/routes/source_intelligence.py` and `backend/app/services/source_intelligence_service.py`:

- Source registry endpoints.
- Source usage policy endpoints.
- Source relationship and claim independence endpoints.
- Evidence gap endpoints.
- Source reliability ledger endpoints.
- Event source conflict matrix endpoint.

Known limitations:

- Source intelligence is deterministic policy logic, not a scoring engine.
- No ingestion, LLM extraction, evidence linking automation, Ask AI, or GraphRAG behavior is implemented.

## Step 11 Watchlist + Personalization API

Step 11 adds declared-interest personalization. Watchlists can rank and filter read models, but must not change event status, claim status, evidence support type, confidence score, or signal score.

### Watchlists

- `GET /api/watchlists`
- `POST /api/watchlists`
- `GET /api/watchlists/:id`
- `PATCH /api/watchlists/:id`
- `DELETE /api/watchlists/:id`
- `GET /api/watchlists/:id/items`
- `POST /api/watchlists/:id/items`
- `PATCH /api/watchlists/:id/items/:itemId`
- `DELETE /api/watchlists/:id/items/:itemId`
- `GET /api/watchlists/:id/preferences`
- `PATCH /api/watchlists/:id/preferences`

Allowed `targetType` values are `entity`, `company`, `person`, `technology`, `policy`, `paper`, `lab`, `topic`, `region`, `source`, `product`, `model`, `repo`, and `organization`.

Allowed `matchMode` values are `exact`, `alias`, `semantic`, `source`, `entity_graph`, and `topic_keyword`.

Validation rules:

- `targetValue` is required.
- `targetEntityId` must reference an existing Entity when provided.
- `targetSourceId` must reference an existing Source when provided.
- Source targets may use `targetSourceId`; non-source targets reject `targetSourceId`.
- Invalid enum values return `422`; missing source/entity IDs return `404`.

### Watchlist Tracking

- `GET /api/watchlists/:id/matches`
- `POST /api/watchlists/:id/recompute-matches`
- `GET /api/watchlists/:id/events`
- `GET /api/watchlists/:id/claims`
- `GET /api/watchlists/:id/signals`
- `GET /api/watchlists/:id/evidence-gaps`
- `GET /api/watchlists/:id/disputed-claims`

Match records include `watchlistItemId`, `targetType`, `targetValue`, `matchedObjectType`, `matchedObjectId`, `matchMode`, `matchScore`, and `matchReasons`.

### Personalized Brief

`GET /api/personalized/brief`

Request filters:

- `watchlistId`
- `dateFrom`
- `dateTo`
- `minConfidence`
- `minSignal`
- `includeCommunitySignals`
- `includeDisputed`
- `includeEvidenceGaps`
- `sourceTypes`
- `categories`

Response sections:

- `confirmedEvents`
- `risingSignals`
- `disputedClaims`
- `developingEvents`
- `evidenceGaps`
- `entityUpdates`
- `sourceUpdates`
- `askSuggestions`

Safety rules:

- `confirmedEvents` excludes weak-signal-only items and requires confirmed/resolved events with confirmed/supported non-community claims.
- `risingSignals` carries the warning: `High signal does not mean confirmed.`
- `disputedClaims` preserves disputed/contradicted/false claim status.
- `evidenceGaps` exposes open EvidenceGaps relevant to matched claims.
- `askSuggestions` are generated from stored matched claims, disputes, or EvidenceGaps only.

### Ask AI Watchlist Filter

`POST /api/ask` accepts `watchlistId` at the top level or inside `filters`.

Rules:

- The watchlist filter restricts retrieval to matched claims/events/sources.
- Ask still requires retrieved Evidence and valid citations.
- If a watchlist has no relevant evidence, Ask returns `insufficient_evidence` rather than inventing an answer.
- Watchlist filtering does not upgrade claim status, event status, confidence score, or signal score.

## Step 11.5 Real Data Cutover APIs

### Ingestion

- `POST /api/admin/jobs/fetch-sources` writes RawItems only when `REAL_INGESTION_ENABLED=true`; otherwise it returns `403 REAL_INGESTION_DISABLED`.
- `POST /api/admin/jobs/fetch-sources/dry-run` fetches and normalizes without writing RawItems.
- `GET /api/admin/ingestion/dry-runs`
- `GET /api/admin/ingestion/dry-runs/:id`

Admin RawItem responses include `dataOrigin` plus `adminMetadata` with source policy and duplicate metadata. RawItem list filters include `dataOrigin`, `sourceType`, `sourceId`, and `reviewStatus`.

### Real Data Evaluation

- `POST /api/admin/evaluation/samples/generate` accepts `dataOrigin` and `realOnly`.
- `POST /api/admin/evaluation/real-data-trial`
- `GET /api/admin/evaluation/real-data-trials`
- `GET /api/admin/evaluation/real-data-trials/:id`

Real-data trial metrics are snapshots from persisted records and QA results; empty real datasets must show empty/zero metrics rather than fabricated evidence.

## Step 12A Topic Intelligence APIs

### Topic Runs

- `POST /api/topic-runs`
- `GET /api/topic-runs`
- `GET /api/topic-runs/:id`
- `POST /api/topic-runs/:id/start`
- `POST /api/topic-runs/:id/cancel`
- `GET /api/topic-runs/:id/status`
- `GET /api/topic-runs/:id/raw-items`
- `GET /api/topic-runs/:id/events`
- `GET /api/topic-runs/:id/claims`
- `GET /api/topic-runs/:id/evidence`
- `GET /api/topic-runs/:id/entities`
- `GET /api/topic-runs/:id/evidence-gaps`
- `GET /api/topic-runs/:id/report`
- `POST /api/topic-runs/:id/regenerate-report`
- `GET /api/topic-runs/:id/graph`
- `GET /api/topic-runs/:id/graph/paths`
- `POST /api/topic-runs/:id/graphrag`
- `POST /api/topic-runs/:id/evaluate`
- `GET /api/topic-runs/:id/evaluation`

Create request:

- `topic: string`
- `userId?: UUID`
- `dateFrom?: datetime`
- `dateTo?: datetime`
- `sourceTypes?: SourceType[]`
- `includeCommunitySignals?: boolean`
- `requirePrimaryEvidence?: boolean`
- `minConfidence?: number`
- `minSignal?: number`

Response includes:

- `topicRun`
- `queryPlan`
- `sourcePlan`
- `report`
- `graph`

Rules:

- `QueryPlan.expandedQueries` expands `具身智能` to include `embodied intelligence`, `embodied AI`, `robotics foundation models`, `robot learning`, and robotics-related terms.
- `SourcePlan` records SourceRegistry and SourceUsagePolicy decisions, including missing registry, prohibited ToS, and non-fetchable ingestion method skips.
- `TopicRunRawItem`, `TopicRunEvent`, `TopicRunClaim`, `IntelligenceReport`, and `TopicGraphView` use persisted structured records only.
- Seed and fixture records are excluded from graph and report outputs.
- When live ingestion/extraction connectors are unavailable, topic runs expose safe limitations and do not fake user-facing data.
