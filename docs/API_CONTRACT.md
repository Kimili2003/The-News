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

Purpose: Answer a question using retrieved claims, evidence, sources, and event context with citations.

Request body:

```json
{
  "question": "string",
  "eventId": "evt_123",
  "filters": {
    "sourceTypes": ["official", "news"],
    "claimTypes": ["verified_fact", "reported_claim"]
  }
}
```

Response `200`:

```json
{
  "answer": "string",
  "citations": [
    {
      "claimId": "clm_123",
      "evidenceId": "evd_123",
      "sourceId": "src_123",
      "supportType": "primary_evidence",
      "url": "https://example.com"
    }
  ],
  "uncertainty": "string",
  "limitations": ["string"]
}
```

Errors:

- `400` invalid question.
- `422` invalid filters.
- `500` server error.

Contract rule: material answers without citations are invalid.

## Admin Pipeline

### POST /api/admin/jobs/fetch-sources

Purpose: Start source ingestion jobs.

Request body:

```json
{
  "sourceIds": ["src_123"],
  "limit": 50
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
  "job": {
    "id": "job_123",
    "type": "extract_claims",
    "status": "running",
    "createdAt": "2026-01-01T00:00:00Z",
    "startedAt": "2026-01-01T00:00:00Z",
    "finishedAt": null
  },
  "steps": [
    {
      "name": "claim_extraction",
      "status": "running",
      "inputCount": 10,
      "outputCount": 3,
      "errorCount": 0
    }
  ]
}
```

Errors: `404`, `500`.

