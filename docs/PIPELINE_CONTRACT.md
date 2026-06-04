# Pipeline Contract

## Pipeline Order

1. Source ingestion
2. Raw document normalization
3. Deduplication
4. Event clustering
5. Entity extraction
6. Claim extraction
7. Evidence linking
8. Contradiction detection
9. Confidence scoring
10. Signal scoring
11. Timeline construction
12. Event intelligence generation
13. User-facing dashboard / Ask AI

## Step Contracts

### 1. Source Ingestion

Input: configured `Source` records.

Output: fetched source payloads and fetch metadata.

Responsibility: retrieve allowed content while preserving source URL, source type, timestamps, fetch status, and provenance.

Failure mode: unavailable source, rate limit, blocked request, malformed response, or terms violation risk.

Retry behavior: retry transient failures with backoff; do not retry permanent validation or authorization failures automatically.

Minimum evaluation requirement: verify each fetched item has source ID, URL, fetched timestamp, and source type.

### 2. Raw Document Normalization

Input: fetched source payloads.

Output: `RawItem` records.

Responsibility: normalize title, text/snippet, author, published time, language, canonical URL, hashes, and metadata.

Failure mode: unsupported content type, missing title, unreadable body, invalid encoding.

Retry behavior: retry only when source content fetch was incomplete; otherwise mark normalization failure.

Minimum evaluation requirement: normalized raw items must preserve source provenance and content hash.

### 3. Deduplication

Input: `RawItem` records.

Output: duplicate groups or unique raw items.

Responsibility: identify duplicate or near-duplicate material using URL canonicalization, content hash, title similarity, source/time window, and entity overlap when available.

Failure mode: false duplicates or missed duplicates.

Retry behavior: deterministic rerun allowed after algorithm or threshold changes.

Minimum evaluation requirement: maintain test examples for exact duplicates, syndicated articles, and distinct articles with similar titles.

### 4. Event Clustering

Input: unique `RawItem` records and extracted/candidate metadata.

Output: candidate `Event` records or raw item to event links.

Responsibility: group raw items describing the same development.

Failure mode: unrelated stories merged, same event split across clusters, weak signals overpromoted.

Retry behavior: rerun clustering for a bounded time window; preserve previous cluster versions for audit once implemented.

Minimum evaluation requirement: review cluster precision and recall on sample items before promotion.

### 5. Entity Extraction

Input: `RawItem` records and candidate events.

Output: `Entity` records and event/claim/entity links.

Responsibility: identify people, companies, governments, labs, products, technologies, papers, policies, and organizations.

Failure mode: missed entity, wrong entity type, alias collision.

Retry behavior: deterministic rerun allowed; entity merges require audit trail in future phases.

Minimum evaluation requirement: sample review of entity name, type, and aliases.

### 6. Claim Extraction

Input: normalized raw items, candidate events, and entities.

Output: candidate `Claim` records with claim type, uncertainty, and extraction metadata.

Responsibility: extract specific statements that can be evaluated against evidence.

Failure mode: summary masquerading as claim, unsupported inference, duplicated claim, wrong claim type.

Retry behavior: rerun with versioned extraction prompt/model; preserve extraction metadata.

Minimum evaluation requirement: human or fixture review that extracted claims are atomic, typed, and not presented as verified before evidence linking.

### 7. Evidence Linking

Input: candidate claims, raw items, sources, and evidence spans.

Output: `Evidence` records connected to `Claim` and `Source`.

Responsibility: assign support type and connect claim to source-backed material.

Failure mode: weak mention labeled as support, missing contradiction, incorrect source link, unverifiable span.

Retry behavior: rerun with versioned linker; never overwrite reviewed links without audit in future phases.

Minimum evaluation requirement: sampled evidence links must be checked for whether they actually support, contradict, mention, or contextualize the claim.

### 8. Contradiction Detection

Input: claims and linked evidence.

Output: contradiction relationships, contradiction counts, disputed statuses.

Responsibility: detect conflicting claims or evidence and mark disputed/contradicted states.

Failure mode: disagreement missed, opinion mistaken for contradiction, temporal update mistaken for contradiction.

Retry behavior: rerun after evidence changes or scoring changes.

Minimum evaluation requirement: fixture set must include direct contradiction, partial contradiction, and non-contradictory context.

### 9. Confidence Scoring

Input: claims, evidence, support types, contradictions, source reliability, and review status.

Output: `confidenceScore` for claims and events.

Responsibility: estimate evidence-backed confidence separately from signal strength.

Failure mode: community volume inflates confidence, contradictions ignored, weak evidence overweighted.

Retry behavior: rerun scoring deterministically when inputs or formula version changes.

Minimum evaluation requirement: tests must prove confidence decreases with contradictions and does not increase from volume alone.

### 10. Signal Scoring

Input: community signals, volume, velocity, source type, GitHub/forum/social activity, and event context.

Output: `signalScore` for events and `volumeScore`/`credibilityScore` for community signals.

Responsibility: measure early attention or momentum without claiming factual confirmation.

Failure mode: signal displayed as fact, spam inflates score, source reliability confused with volume.

Retry behavior: rerun with bounded time windows and spam filters.

Minimum evaluation requirement: tests must prove signal score remains separate from confidence score.

### 11. Timeline Construction

Input: events, claims, evidence, source timestamps, and raw item publish times.

Output: `TimelineItem` records.

Responsibility: build a dated sequence of event evolution with supporting source references where possible.

Failure mode: wrong chronology, unsourced timeline item, timezone error.

Retry behavior: rerun after evidence or timestamp corrections.

Minimum evaluation requirement: timeline items must have `happenedAt`, event ID, confidence score, and source/claim/evidence reference when available.

### 12. Event Intelligence Generation

Input: event, claims, evidence, entities, timeline, contradictions, confidence score, and signal score.

Output: event summaries, impact notes, uncertainty, and possible developments.

Responsibility: synthesize intelligence while preserving claim/evidence distinctions.

Failure mode: unsupported summary, hidden dispute, prediction presented as fact, missing uncertainty.

Retry behavior: rerun with versioned generation prompt/model; generated text must be traceable to claims/evidence.

Minimum evaluation requirement: generated intelligence must cite or map to underlying claims and must preserve disputed/unclear points.

### 13. User-Facing Dashboard / Ask AI

Input: API read models and retrieved claims/evidence/sources.

Output: dashboard views and cited Ask AI answers.

Responsibility: expose evidence-backed intelligence to users without collapsing fact, signal, opinion, inference, prediction, or dispute.

Failure mode: uncited answer, hidden contradiction, score confusion, source type ignored.

Retry behavior: Ask AI may retry retrieval/generation, but final answer must include citations or state insufficient evidence.

Minimum evaluation requirement: UI and Ask tests must verify citations, claim type labels, score separation, and disputed claim visibility.

