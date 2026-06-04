# QA Checklist

## Architecture Contract Consistency

- Product remains evidence-backed intelligence, not generic news aggregation.
- GraphRAG is future-phase only.
- Event, Claim, Evidence, Source, Entity, TimelineItem, CommunitySignal, Watchlist, and WatchlistItem are preserved as canonical objects.
- Module dependency order matches `ARCHITECTURE_CONTRACT.md`.
- Agent ownership boundaries are clear.

## Schema Consistency

- Required entities match `DATA_MODEL_CONTRACT.md`.
- Enums match exactly:
  - EventStatus
  - ClaimType
  - ClaimStatus
  - SupportType
  - SourceType
- Claim links to Event.
- Evidence links to Claim and Source.
- CommunitySignal is modeled separately from Claim facts.
- WatchlistItem can reference monitored targets without changing core truth status.

## API Response Consistency

- API endpoints match `API_CONTRACT.md`.
- Responses include required evidence, source, score, and uncertainty fields.
- Errors use the standard error shape.
- Status codes match the endpoint contract.
- Pagination shape is stable for list endpoints.

## Frontend / Backend Alignment

- Frontend consumes API fields without inventing truth labels.
- Claim type and claim status are rendered directly from backend data.
- Confidence score and signal score are shown separately.
- Event detail can display claims, evidence, timeline, entities, and sources from API responses.
- Ask AI response citations can be rendered from API citation fields.

## Evidence Citation Correctness

- Every important claim has at least one evidence relationship or is clearly marked unverified/unclear.
- Evidence includes claim ID, source ID, support type, and URL.
- `mentions` and `context` are not treated as direct support.
- Contradictory evidence remains visible.
- Primary and secondary evidence are distinguishable.

## Claim Extraction Correctness

- Extracted claims are atomic and testable.
- Claims are classified using `ClaimType`.
- Community claims are not upgraded to verified facts without evidence.
- Inferences and predictions include uncertainty.
- Extraction metadata is preserved for audit.

## Confidence / Signal Separation

- Confidence score reflects evidence support and contradiction state.
- Signal score reflects volume, velocity, and community/source activity.
- Community volume does not increase confidence by itself.
- UI labels and API fields keep the scores separate.

## Hallucination Prevention

- Ask AI must cite claim/evidence/source records for material answers.
- Ask AI must state insufficient evidence instead of guessing.
- Generated event intelligence must map back to claims and evidence.
- No uncited factual claim should appear in generated summaries.

## Source Type Handling

- Source type is stored on Source and RawItem.
- Official, government, company, academic, news, forum, social, GitHub, and database sources are handled distinctly.
- Community and social sources are eligible for signal detection but not automatic fact confirmation.
- Source reliability is not treated as the same thing as support type.

## Admin Pipeline Observability

- Admin jobs expose job ID, type, status, timestamps, and step status.
- Pipeline steps record input count, output count, and error count.
- Failure mode and retry behavior are visible.
- Failed extraction/linking/scoring outputs are not silently promoted.

## No Fake Production Implementation

- Placeholder directories are acceptable in Step 1.
- Fake pipeline outputs are not acceptable as production data.
- Demo data must be explicitly labeled demo when introduced in a future step.
- Mock services must not masquerade as real ingestion, extraction, linking, scoring, or Ask AI.
- Tests must not assert fake behavior as if it were evidence-backed intelligence.

