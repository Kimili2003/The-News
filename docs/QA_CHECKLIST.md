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
- Source registry policy is checked before any future ingestion.
- A source can confirm only within its confirmation scope/domain expertise.
- `tosRiskLevel=prohibited` blocks future ingestion.
- News and secondary reports require corroboration for confirmed status.
- Multiple links from copied, syndicated, derived, or republished sources count as one root source group.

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

## Step 3 API Checks

- `GET /api/events` returns paginated `items`, `limit`, `offset`, and `total`.
- Event filters preserve separate confidence and signal thresholds.
- Event detail includes source type summary.
- Event claims preserve explicit `claimType`, including `community_signal`.
- Evidence responses include `claimId`, `sourceId`, `supportType`, and source metadata.
- Missing resources return the standard error envelope.
- Invalid enum values return validation errors in the standard error envelope.
- Ask AI returns a safe unsupported/insufficient response without fake citations when no supported graph query applies; future admin pipeline endpoints still return `501` without fake job IDs.

## Step 4 Frontend Checks

- Dashboard and event detail pages fetch through the typed API client.
- Dashboard filters use API query fields for status, category, source type, confidence score, and signal score.
- Confirmed events, rising signals, disputed claims, and developing events are visually separate.
- Community signals are labeled as unconfirmed and are not presented as facts.
- Event detail groups claims by claim type and preserves claim status labels.
- Evidence cards display support type, source type, URL, quote, and confidence score.
- `mentions` evidence is labeled as a mention, not support.
- Confidence score and signal score remain separate labels and values across the UI.
- Loading, error, and empty states are visible and tested.
- Existing frontend Ask placeholder does not call a generation endpoint until a coordinated Ask UI is implemented.

## Step 4A Source Intelligence Checks

- SourceRegistry records include evidence level, confirmation scope, ingestion method, ToS risk, and max claim status.
- SourceUsagePolicy rejects forum/social/community confirmation.
- Official, government, company, academic, GitHub, and database confirmation is domain-scoped.
- Company sources cannot confirm competitor claims.
- Academic sources cannot confirm production deployment claims outside academic scope.
- GitHub records cannot confirm market adoption.
- `mentions` evidence does not count as support.
- Source relationships prevent copied/syndicated reports from counting as independent confirmations.
- Unknown source relationships do not automatically count as high-confidence independent support.
- Evidence gaps can be opened, resolved, and audited.
- Reliability ledger summaries do not delete historical entries.
- Conflict matrix exposes supports, contradicts, mentions, context, and no-evidence cells.
- No ingestion, extraction, scoring, Ask AI, or GraphRAG behavior is introduced in Step 4A.

## Step 5 Source-Aware Ingestion Checks

- Fetch-source jobs check `SourceRegistry` before connector execution.
- Missing registry, prohibited ToS risk, missing URL, unsupported connector, connector failure, and duplicate cases are logged in pipeline steps.
- Community/forum/social source RawItems are marked signal-capable only and cannot confirm facts.
- Connector tests use mocked RSS, GitHub releases, arXiv, and Hacker News responses.
- Reddit connector returns an explicit deferred/skipped result unless safe API configuration exists.
- Normalized RawItems include source ID, source type, URL, canonical URL, fetched timestamp, raw hash, content hash, and review status.
- Exact duplicate RawItems are not inserted twice.
- Similar-title candidates are exposed for review and not automatically merged.
- Pipeline runs expose source, fetched, inserted, duplicate, skipped, and failed counts.
- Admin raw item APIs preserve provenance when updating, ignoring, creating event candidates, or attaching to events.
- Raw item event candidates are not confirmed events and do not create claims, evidence, confidence scores, Ask AI output, or GraphRAG data.
- `cluster-events` and `extract-claims` continue returning `501 Not Implemented`.

## Step 6 Extraction Pipeline Checks

- Extraction services call LLMs only through `LLMProvider`, passing explicit source context into entity, claim, and support-classification calls.
- Invalid LLM JSON/schema output is rejected and logged.
- Schema tests cover entity confidence, claim `sourceGrounded`, evidence-classification `items`, and contradiction `claimA`/`claimB`/`evidenceA`/`evidenceB` output shapes.
- Entity candidates require evidence spans present in RawItem title, snippet, or raw text.
- Entity approval resolves duplicate names case-insensitively.
- Claim candidates require evidence spans unless they are explicit inferences with assumptions and evidence gaps.
- Source policy prevents community/forum/social sources from creating verified facts or confirmed status.
- News sources create reported claims and secondary report evidence unless corroborated later.
- GitHub records confirm repository activity only, not market adoption.
- Academic sources confirm research/benchmark scope only, not deployment.
- Evidence spans are short, present in RawItem content, and linked to raw item/source/claim only on approval.
- `mentions` and `context` are not direct support.
- Secondary reports are not primary evidence.
- Contradiction candidates are visible and do not automatically mark claims false.
- Evidence gaps are created for missing official confirmation, secondary-only reports, missing primary evidence, missing independence, missing contradiction checks, and benchmark/source-support gaps.
- Approve/reject/request-revision APIs preserve review state and reject missing resources with standard error envelopes.
- Pending extraction outputs are not shown as production intelligence.
- No final confidence scoring, signal scoring, Ask AI, GraphRAG, or full event clustering is introduced.

## Step 7 Scoring Checks

- Confidence scorer exists and is deterministic/rule-based, not LLM-assigned.
- Signal scorer exists and remains separate from confidence.
- Dispute scorer exists and uses only stored evidence, contradiction, policy, and gap state.
- Score explanations include components, reasons, limitations, and EvidenceGaps.
- SourceRegistry/SourceUsagePolicy affects confidence and confirmed status.
- Source relationships/evidence independence groups prevent copied, syndicated, derived, or republished links from counting as independent confirmations.
- SourceReliabilityLedger or source reliability priors affect the reliability component without making unknown sources high reliability.
- EvidenceGaps reduce/cap confidence and remain visible.
- `mentions` and `context` never increase support.
- Secondary reports are capped unless corroborated by primary/direct independent evidence.
- Community/forum/social sources may raise signal but cannot create high-confidence confirmed facts.
- High signal can coexist with low confidence and must be visible through admin APIs.
- Predictions and opinions cannot become confirmed facts.
- Official contradiction prevents confirmed status and can create disputed/contradicted status.
- `false` is rare and requires strong policy-valid contradiction plus weak support.
- Event aggregation uses claim confidence for confidence and community/signal inputs for signal.
- Scoring runs and steps expose target, status, counters, timestamps, errors, and metadata.
- Score APIs and admin visibility endpoints use stored scoring output and do not return fake explanations.
- No Ask AI, GraphRAG, ingestion, extraction, full event clustering, or black-box scoring is introduced.

## Step 8A Event Clustering / Timeline / Lifecycle Checks

- Event candidate generator reads reviewed RawItems/Claims/Evidence/Entities and source/scoring context.
- Same-event fixtures cluster through multiple agreeing signals.
- Unrelated same-company fixtures do not merge.
- Title similarity alone is insufficient.
- Entity overlap alone is insufficient.
- Community-only candidates are `weak_signal`, not confirmed.
- Source diversity is limited by source independence/root-source relationships.
- Distant time windows require strong claim and entity overlap.
- Official sources strengthen candidates only within source policy scope and still require review.
- Candidate approval creates/updates Event, EventItem, EventEntity, and claim event association as appropriate.
- Candidate rejection creates no production Event.
- Merge guard blocks unsafe broad-entity or different-claim merges.
- Lifecycle `confirmed` requires policy-valid evidence.
- High signal alone never confirms.
- Official contradiction creates disputed/debunked lifecycle behavior as appropriate.
- Timeline rebuild is chronological and includes first_seen, community_signal, official_statement, confirmation, contradiction/denial, status_change, and evidence_gap_update where data exists.
- Related-event detection returns only real related events based on shared entities/claims/sources/continuation.
- Admin and public Step 8A APIs return standard response and error shapes.
- No Ask AI, GraphRAG, graph tables, predictions, fake clustering output, unsupported event merging, or confirmed events from community signal alone are introduced.

## Step 8B Evidence Graph Checks

- Graph tables exist for `graph_nodes`, `graph_edges`, `graph_build_runs`, and `graph_retrieval_traces`.
- Graph node types are limited to event, claim, evidence, source, entity, timeline item, community signal, evidence gap, source registry, and source group.
- Graph edge types are limited to the Step 8B contract list.
- Builder creates graph nodes from persisted structured records only.
- Builder creates graph edges from existing stored relationships only.
- Raw article text and LLM guesses do not create graph edges.
- Builds are idempotent and do not duplicate `(nodeType, refId)` nodes or `(source, target, edgeType)` edges.
- Build runs log status, timestamps, created counts, errors, and metadata.
- Official support fixtures create claim -> evidence -> source -> source registry paths.
- Official contradiction fixtures create contradiction paths.
- Mentions-only evidence creates mentioned-by edges, not support edges.
- Context and secondary-report evidence do not become primary support.
- Community signal paths are present where data exists and carry cannot-confirm-fact limitations.
- Evidence gap paths are present where data exists.
- Source derived/independent relationships are represented.
- Related-event edges are based on structured event/entity/claim/source relationships.
- Retrieval query types return nodes, edges, evidence paths, source paths, limitations, and trace IDs.
- Retrieval traces are persisted and readable by API.
- Graph context builder refuses unsupported query types and returns limitations for insufficient data.
- Admin graph build APIs and public graph retrieval APIs return standard response and error shapes.
- No Ask AI answer generation, full GraphRAG, speculative graph inference, fake paths, Neo4j migration, or heavy graph visualization is introduced.

## Step 9 Ask AI Checks

- Step 8B final QA status is PASS before Step 9 verification begins.
- Ask service files exist under `backend/app/services/ask/`.
- Classifier covers supported query types and unsupported/unsafe categories, including Chinese examples where present.
- Metadata filters affect retrieval: source type, evidence level, claim type/status, entity, event/claim/source IDs, date range, min confidence/signal, community/disputed inclusion, primary evidence, and source independence.
- Ask retrieval uses Step 8B graph retrieval/context services and returns trace IDs plus graph paths.
- Evidence context separates supporting evidence, contradicting evidence, mentions-only evidence, context evidence, sources, evidence gaps, source limitations, confidence, signal, timeline, and graph paths.
- Mentions/context are never used as support.
- Community signal is labeled signal-only and cannot confirm facts.
- Citation validator accepts policy-valid supporting evidence and rejects mentions/context, not-in-path citations, policy-invalid citations, and ungrounded evidence text.
- Insufficiency detector returns `insufficient_evidence`, `signal_only`, or `unsupported` when evidence is absent, signal-only, policy-disallowed, blocked by EvidenceGaps, independence-limited, contradicted, or graph-path missing.
- Answer generator uses deterministic structured-context templates in local/tests and does not require live LLM credentials.
- Answer sections include Direct Answer, Evidence Supported Claims, Contradicting or Limiting Evidence, Evidence Gaps / Uncertainty, Confidence / Signal Note, Sources, and Community Signals when relevant.
- Ask APIs return standard validation errors and safe unsupported responses.
- Ask runs and Ask run evidence/citation validation rows are logged and readable through admin endpoints.
- Tests include supported official primary citation, disputed claim, insufficient mentions/context, community signal confirmation question, evidence gap, source independence limitation, confidence explanation, and signal explanation fixtures.
- No free-form LLM knowledge, fake citations, fake graph paths, raw article-only RAG, broad prediction, or medical/legal/financial conclusions are introduced.

## Step 10 Evaluation + QA Hardening Checks

- Step 8B and Step 9 dependency smoke checks pass before Step 10 verification begins.
- `evaluation_samples`, `evaluation_results`, `evaluation_runs`, and `qa_findings` exist and have enum constraints matching `DATA_MODEL_CONTRACT.md`.
- Samples reference real Events, Claims, Evidence, Sources, Ask runs, graph traces, or pipeline runs; no fake sample targets are created.
- Empty datasets return empty sample lists with an explanation.
- Sample metadata includes why the record was selected.
- Claim support evaluator checks evidence existence, evidence text/span presence, source relationship, support type semantics, and source policy.
- Mentions/context are not support and secondary reports are not primary evidence.
- Community/forum/social sources may generate signal but cannot directly confirm facts.
- Citation evaluator rejects missing evidence, fabricated evidence IDs, citations outside retrieved paths, invalid support types, missing source URLs where required, and citations that do not match the cited claim/event context.
- Ask evaluator flags supported answers without retrieved valid evidence usage, overstatement of high-signal/low-confidence cases, and hidden EvidenceGaps/source limitations.
- Graph retrieval evaluator verifies persisted nodes/edges, claim-evidence-source path completeness, graph trace completeness, and no raw-article-only source of truth.
- Scoring evaluator checks confidence/signal separation, community-only high confidence, blocking EvidenceGap confidence caps, official contradictions/disputes, source independence, mentions/context non-support, and secondary report caps.
- Source policy evaluator checks SourceRegistry presence, prohibited source ingestion/use, community source fact confirmation, and duplicate/derived source inflation risks.
- QA audit stores findings for fake/mock/placeholder production markers, direct LLM boundary risks, fake citation/graph markers, confidence/signal mixing, mentions-as-support risk, and community signal fact-boundary risk.
- Admin APIs work for evaluation runs, sample generation, sample list/detail/patch/review, result list/detail, QA findings list/detail/patch, QA audit, metrics, and metrics summary.
- Metrics catalog includes all Step 10 required metrics and MVP thresholds.

## Step 11 Watchlist + Personalization Checks

- Previous Step 10 PASS record exists before Step 11 verification begins.
- Watchlist CRUD works.
- WatchlistItem CRUD works.
- Invalid target types return validation errors.
- Missing target Entity/Source IDs return 404.
- Preferences warn when disputed claims, EvidenceGaps, or community signals are muted.
- Entity, alias, source, graph-neighborhood, and cautious keyword matching produce scores and reasons.
- Broad generic `AI` topic does not overmatch unrelated events.
- Personalized brief returns Confirmed Events, Rising Signals, Disputed Claims, Developing Events, EvidenceGaps, Entity Updates, Source Updates, and Ask Suggestions.
- Confirmed Events exclude weak-signal-only items.
- Rising Signals include high-signal low-confidence items and warn that high signal does not mean confirmed.
- Disputed Claims section includes disputed claims without upgrading status.
- EvidenceGaps section includes open matched EvidenceGaps.
- Confidence Score and Signal Score display separately in backend response and frontend UI.
- Personalization does not alter Event.status, Claim.status, Evidence.supportType, confidence_score, or signal_score.
- Ask AI watchlist filter restricts retrieval and still requires evidence/citations.
- Empty or unmatched watchlist Ask requests return insufficient evidence, not fabricated answers.
- Frontend watchlist and personalized brief pages render warnings, match reasons, disputed claims, and EvidenceGaps.
- Backend tests, frontend tests, frontend typecheck, and Alembic SQL generation pass.
- Backend tests cover sampler, claim support, citation, Ask evaluator, graph evaluator, scoring evaluator, source policy, QA audit, and APIs.
- Frontend Evaluation Console is optional; backend-only scope must be documented if skipped.

## Step 11 Watchlist + Personalization Checks

- Previous Step 1-10 PASS records exist before Step 11 verification.
- Watchlist CRUD and item CRUD work.
- Invalid target types are rejected and invalid entity/source IDs return 404.
- Preferences warn when disputed claims, EvidenceGaps, or community signals are muted.
- Matching covers entity exact, alias, source, graph-neighborhood, and keyword cases.
- Broad keyword-only targets do not overmatch unrelated records.
- Match records include match mode, score, object type/id, and reason strings.
- Personalized brief separates Confirmed Events, Rising Signals, Disputed Claims, Developing Events, EvidenceGaps, Entity Updates, Source Updates, and Ask Suggestions.
- Rising Signals show `High signal does not mean confirmed.`
- Personalization does not alter event or claim status.
- Confidence Score and Signal Score remain separate in API responses and frontend UI.
- Ask AI `watchlistId` filters retrieval while preserving evidence/citation/uncertainty requirements.
- Frontend watchlist and personalized brief pages render safety notes, match reasons, disputed claims, EvidenceGaps, loading/error/empty states, and controls for declared targets.

## Step 12A Topic-Driven Real-Data Intelligence Checks

- Previous source registry, real ingestion, extraction, scoring, clustering, graph retrieval, Ask AI, evaluation, and seed-exclusion checks pass smoke verification.
- `POST /api/topic-runs` creates a pending TopicRun and `POST /api/topic-runs/:id/start` records stage transitions.
- `QueryPlan` expands `具身智能` into Chinese and English retrieval hints and marks expansion as non-evidence metadata.
- `SourcePlan` uses SourceRegistry and SourceUsagePolicy, blocks missing registry/prohibited/non-fetchable sources, and explains blocked reasons.
- Topic ingestion binds only `RawItem.dataOrigin=real_ingestion` rows to `TopicRunRawItem`; seed/fixture RawItems do not appear.
- Topic extraction/scoring/clustering operate on TopicRun-scoped records and preserve confidence/signal separation, support type semantics, disputed claims, and EvidenceGaps.
- Topic graph views use structured nodes and edges for topic, event, claim, evidence, source, entity, evidence_gap, and community_signal records.
- Supports, contradicts, mentions, context, community-signal, and evidence-gap relationships remain visually and semantically distinct.
- Topic GraphRAG returns graph paths plus Evidence citations before making material claims and returns insufficient evidence when no valid citations exist.
- Intelligence reports include citations tied to Evidence records, visible EvidenceGaps, visible disputed/unclear points, source limitations, and signal-only community labels.
- Evaluation detects seed/fixture leakage, invalid citations, hidden EvidenceGaps, invalid graph paths, and community signal presented as fact.
- Frontend topic input/report/graph/Q&A surfaces render API data, citations, EvidenceGaps, warnings, and empty/error states without static fake intelligence.
