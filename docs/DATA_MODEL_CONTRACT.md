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

Optional fields:

- `text: string`
- `snippet: string`
- `author: string`
- `publishedAt: string`
- `canonicalUrl: string`
- `contentHash: string`
- `metadata: object`

Relationships:

- Belongs to `Source`.
- May produce many `Claim`.
- May produce many `Evidence`.
- May be attached to one or more `Event`.

Status enum: future ingestion status may be added, but Step 1 does not define one.

Allowed source types: all `SourceType` values.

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

Status enum: none in Step 1.

Allowed source types: N/A directly; source-target watchlist items may reference any `SourceType`.

Allowed claim types: N/A.

Allowed evidence support types: N/A.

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
