# Definition of Done

## Project-Level Acceptance Standards

The project is done only when the system preserves evidence-backed intelligence behavior across data model, API, pipeline, frontend, Ask AI, tests, and documentation.

Every important user-facing claim must include:

- Claim type.
- Claim status.
- Evidence links.
- Source type.
- Support or contradiction status.
- Confidence score.
- Uncertainty.

## Not Done Conditions

The project is not done if:

- Claims are not linked to evidence.
- Evidence is not linked to sources.
- Community signals are shown as facts.
- Ask AI answers without citations.
- Confidence and signal scores are mixed.
- Source type is ignored.
- Disputed claims are hidden.
- GraphRAG is implemented before evidence graph data exists.
- Mock data is presented as real pipeline output.
- Tests do not cover core contracts.
- API responses omit fields required by frontend evidence displays.
- Pipeline jobs are unobservable.
- Claim extraction produces broad summaries instead of atomic claims.
- Evidence linking treats mentions as support.
- Generated summaries hide uncertainty or contradictions.

## Step 1 Acceptance

Step 1 is done when:

- Repository foundation directories exist: `frontend/`, `backend/`, `docs/`, `infra/`, `scripts/`.
- Architecture, data model, API, pipeline, agent plan, definition of done, and QA docs exist.
- README identifies the product, current phase, repo structure, and source-of-truth docs.
- No production features, fake pipelines, fake GraphRAG, or mock intelligence outputs are created.
- Existing files are preserved.

## Future Implementation Acceptance

## Step 2 Acceptance

Step 2 is done when:

- Canonical backend models exist for Source, RawItem, Event, Claim, Evidence, Entity, TimelineItem, CommunitySignal, Watchlist, and WatchlistItem.
- Join tables exist for Event/RawItem, Event/Entity, and Claim/Entity relationships.
- Alembic can create the schema.
- Pydantic schemas reject invalid canonical enum values.
- Tests cover required tables, relationships, enum validation, score separation, and community signal separation.
- Development seed data is clearly labeled and not represented as real pipeline output.
- Real data cutover work must include explicit `data_origin` provenance, seed/fixture exclusion in user-facing intelligence paths, dry-run reporting for ingestion, and a `REAL_INGESTION_ENABLED` guard before any real RawItem writes.
- Embeddings and GraphRAG remain deferred.

## Step 3 Acceptance

Step 3 is done when:

- Backend REST routes exist for the event, claim, evidence, and source endpoints in `API_CONTRACT.md`.
- API responses preserve `Claim -> Evidence -> Source` and `Claim -> Event`.
- `confidenceScore` and `signalScore` remain separate response fields.
- `community_signal` claims remain `community_signal` in API output.
- Ask AI returns safe unsupported/insufficient responses without fake citations when no supported graph query applies; future admin pipeline job endpoints return explicit `501 Not Implemented` responses without fake job IDs.
- Tests cover API response shape, filters, validation, source metadata, evidence relationships, and future-phase `501` behavior.
- No frontend, ingestion, extraction, scoring, Ask AI, or GraphRAG implementation is introduced.

## Step 4 Acceptance

Step 4 is done when:

- A production frontend exists for the dashboard and event detail views.
- The frontend uses a typed API client for backend reads instead of hardcoded production data.
- Dashboard sections show confirmed events, rising signals, disputed claims, and developing events from API responses.
- Event detail separates claims by claim type and status, including community signals.
- Evidence cards show support, contradiction, mention, context, and source metadata without treating mentions as support.
- Confidence score and signal score are labeled and rendered separately.
- Loading, error, and empty states exist for dashboard and event detail data.
- Ask AI is displayed only as a future placeholder and does not generate answers.
- Frontend tests cover score separation, claim grouping, evidence/source visibility, timeline rendering, API client errors, and empty/error states.
- No ingestion, extraction, evidence linking, scoring, Ask AI, admin console, auth, or GraphRAG implementation is introduced.

## Step 4A Acceptance

Step 4A is done when:

- Source registry metadata exists for evidence level, confirmation scope, ingestion method, ToS risk, corroboration requirement, and max claim status.
- Source usage policy prevents community, forum, and social sources from confirming facts.
- Official, government, company, academic, GitHub, and database sources can confirm only within domain scope.
- News and secondary reports require corroboration before confirmed claim status.
- Evidence classified as `mentions` is not treated as support.
- Source relationships and evidence independence groups prevent multiple links from the same root source counting as independent confirmations.
- Evidence gaps can track missing official confirmation, primary evidence, independent reports, contradiction checks, and source independence.
- Source reliability ledger records domain-specific history without overwriting previous entries.
- Event source conflict matrix exposes supports, contradicts, mentions, context, and no-evidence cells.
- Tests cover policy rules, independence grouping, evidence gaps, reliability ledger, conflict matrix, API validation, and missing-resource errors.
- No ingestion, LLM extraction, scoring engine, Ask AI, or GraphRAG implementation is introduced.

## Step 5 Acceptance

Step 5 is done when:

- Ingestion consults `SourceRegistry` and source usage policy before fetching.
- Sources without registry records and sources with `tosRiskLevel=prohibited` are skipped and logged.
- Community, forum, and social sources can be ingested only as signal-capable RawItems and cannot confirm facts.
- RSS, GitHub releases, arXiv, and Hacker News connectors parse mocked responses without live network tests.
- Reddit ingestion is explicitly skipped/deferred unless safe credentials and terms review exist.
- Normalization creates RawItems with source ID, source type, URL, canonical URL, fetched timestamp, raw hash, content hash, and review status.
- Deduplication prevents exact duplicate RawItem insertion and exposes similar-title candidates for review.
- Pipeline runs and step logs record source counts, fetched counts, inserted counts, duplicate counts, skipped counts, failed counts, status, and errors.
- Admin APIs expose raw item list/detail/update/ignore/create-event-candidate/attach-to-event/duplicates and pipeline run list/detail.
- `fetch-sources` is implemented as a real source-aware ingestion job.
- `cluster-events` and `extract-claims` remain explicit `501 Not Implemented` endpoints.
- No claims, evidence, confirmed events, confidence scores, LLM calls, Ask AI answers, or GraphRAG behavior are introduced.

## Step 6 Acceptance

Step 6 is done when:

- Extraction uses an injectable `LLMProvider` abstraction with explicit `source_context` arguments where required, and tests use mocked providers only.
- LLM outputs are strictly validated by Pydantic schemas before review items are created.
- Structured extraction schemas match the Step 6 contract, including evidence-classification `items` and contradiction `claimA`/`claimB`/`evidenceA`/`evidenceB` fields.
- Entity, claim, evidence span, support classification, contradiction, and evidence-gap candidates are reviewable.
- Entity candidates require spans present in RawItem content and resolve case-insensitively on approval.
- Claim candidates are atomic, source-policy constrained, and not exposed as production intelligence while pending.
- Evidence spans are present in RawItem content, length-bounded, linked to raw item/source/claim upon approval, and never invented.
- `mentions` and `context` are not treated as support; secondary reports are not primary evidence.
- Community/forum/social sources cannot create verified facts or direct factual support.
- Contradiction candidates remain visible but do not automatically mark claims false.
- Evidence gaps are generated for community-only, secondary-only, missing primary/official/independent/contradiction/benchmark-support cases.
- Admin APIs expose extraction run status/results and review approve/reject/request-revision workflows.
- No final scoring engine, Ask AI, GraphRAG, full event clustering, fake extraction output, or confirmed event auto-creation is introduced.

## Step 7 Acceptance

Step 7 is done when:

- Confidence scoring is deterministic, rule-based, explainable, and uses stored evidence, source policy, source reliability, source independence, contradictions, recency, and EvidenceGaps.
- Signal scoring is separate from confidence and uses community volume, growth-rate proxy, entity importance, cross-platform presence, novelty proxy, and credibility hint without upgrading confidence or claim status.
- Community-only claims cannot become high-confidence confirmed facts.
- `mentions` and `context` do not count as support.
- Secondary-report-only claims are capped unless corroborated by primary/direct independent evidence.
- Open blocking EvidenceGaps cap confidence and appear in score explanations.
- Prediction and opinion claims cannot become confirmed facts.
- Dispute scoring supports `confirmed`, `supported`, `unverified`, `disputed`, `contradicted`, `false`, and `unclear`; `false` remains rare and requires strong policy-valid contradiction plus weak support.
- Score explanations persist target type/id, confidence score/band, signal score/band, status, components, reasons, limitations, and EvidenceGaps.
- Event aggregation updates confidence, signal, status, and importance while keeping signal separate from confidence.
- Scoring runs and steps are observable through admin APIs.
- Admin APIs expose low-confidence/high-signal claims, disputed claims, and claims with open EvidenceGaps.
- Tests cover confidence rules, signal separation, dispute/status rules, explanations, event aggregation, and APIs.
- No Ask AI, GraphRAG, ingestion, extraction, event clustering, fake score output, or black-box LLM scoring is introduced.

## Step 8A Acceptance

Step 8A is done when:

- Event candidate generation uses reviewed RawItems, Claims, Evidence, Entities, SourceRegistry policy, source type, source independence, confidence/signal scores, categories, and time windows.
- Clustering uses title/text similarity, claim similarity, entity overlap, source diversity, source independence, time proximity, and category match.
- Generation creates reviewable EventCandidates and never automatically confirms production Events.
- Community-only/high-signal candidates become `weak_signal`, not `confirmed`.
- Title similarity alone, entity overlap alone, broad shared company/entity overlap, and distant time windows without strong claim/entity overlap do not merge unrelated events.
- Merge guard rejects or flags unsafe merges for unrelated broad entity overlap, no meaningful claim/evidence relation, contradiction without clear relation, too-broad windows, community signal plus different official fact, and source independence limits.
- Lifecycle statuses are deterministic and limited to `weak_signal`, `reported`, `confirmed`, `disputed`, `debunked`, `resolved`, and `developing`.
- `confirmed` requires policy-valid evidence; signal alone never confirms.
- Timeline rebuilding creates chronological first-seen, community-signal, media-report, official-statement, confirmation, denial/contradiction, follow-up, status-change, and evidence-gap-update items where data exists.
- Related-event detection uses real shared entities, claims, sources, or continuation signals and does not fabricate related events.
- Admin APIs expose candidate generation/review, clustering runs, timeline rebuild, and lifecycle recomputation.
- Public APIs expose event timeline, related events, and lifecycle.
- Tests cover clustering positives/negatives, weak-signal handling, source independence limits, lifecycle, timeline, candidate approval/rejection/merge guard, and APIs.
- No Ask AI, GraphRAG, graph tables, predictions, unsupported event merging, or confirmed events from community signal alone are introduced.

## Step 8B Acceptance

Step 8B is done when:

- Graph tables exist for nodes, edges, build runs, and retrieval traces.
- Allowed graph node types and edge types are constrained to the Step 8B contract.
- Graph builder creates nodes from persisted structured records only.
- Graph builder creates edges only from existing structured relationships and does not infer from raw text or LLM guesses.
- Graph builder is idempotent and avoids duplicate nodes/edges.
- Build runs record status, timestamps, created counters, errors, and metadata.
- Evidence edge semantics preserve support, contradiction, mention, context, and secondary-report distinctions.
- Mentions-only evidence creates `claim_mentioned_by_evidence`, not `claim_supported_by_evidence`.
- Community signal paths exist where data exists and explicitly cannot confirm facts.
- Evidence gaps and source independence/derivation relationships are represented.
- Related-event edges use real structured related-event detection.
- Retrieval supports `claim_support_check`, `contradiction_check`, `source_comparison`, `related_event_lookup`, `entity_event_history`, `evidence_gap_explanation`, and `community_signal_trace`.
- Retrieval responses expose nodes, edges, evidence paths, source paths, limitations, and trace IDs.
- Retrieval traces are persisted and can be read back through API.
- Graph context builder prepares future Ask AI context but does not generate final answers.
- Tests cover fixtures for official support, official contradiction, mentions-only, community signal, evidence gap, source relationship, related event, idempotency, build run logging, retrieval traces, context limitations, and APIs.
- No Ask AI answer generation, full GraphRAG, speculative inference, raw article-only GraphRAG, Neo4j migration, fake paths, or heavy graph visualization is introduced.

## Step 9 Acceptance

Step 9 is done when:

- Ask question classifier supports `claim_support_check`, `contradiction_check`, `source_comparison`, `related_event_lookup`, `entity_event_history`, `evidence_gap_explanation`, `community_signal_trace`, `event_summary_with_evidence`, `confidence_explanation`, and `signal_explanation`.
- Unsupported/safe categories return controlled unsupported responses for unsupported prediction, financial advice, medical advice, legal conclusion, personal judgment, unsupported fact claim, and raw speculation.
- Ask metadata filters affect retrieval and are not silently ignored.
- Retrieval uses Step 8B graph retrieval/context building plus persisted Claims, Evidence, Sources, SourceRegistry policy, EvidenceGaps, source relationships/independence, ScoreExplanations, TimelineItems, and graph paths.
- Evidence context separates supporting, contradicting, mentions-only, and context evidence.
- Mentions/context cannot become support citations.
- Community signal is labeled signal-only unless answering whether discussion exists.
- Citation validator rejects citations that are outside retrieved graph paths, policy-invalid, not grounded by evidence text, or not valid for the answer support type.
- No valid supporting citation for a support-style answer returns `insufficient_evidence`.
- Insufficiency detector handles no evidence, only mentions/context, only community signal, policy disallowance, blocking EvidenceGaps, insufficient independence, contradiction overstatement, and missing graph paths.
- Answer generator uses structured retrieved context only and includes Direct Answer, Evidence Supported Claims, Contradicting or Limiting Evidence, Community Signals when relevant, Evidence Gaps / Uncertainty, Confidence / Signal Note, and Sources.
- Ask run and Ask run evidence validation logs are persisted.
- `POST /api/ask`, `GET /api/admin/ask-runs`, `GET /api/admin/ask-runs/{id}`, and `GET /api/admin/ask-runs/{id}/evidence` work.
- Tests cover classifier, filters, graph retrieval traces/paths, citation validation, insufficiency, answer sections/no invented citations, API validation, unsupported response, and Ask run logging.
- No broad prediction engine, legal/medical/financial conclusion engine, raw article-only RAG, fake citation, fake graph path, or free-form LLM answer is introduced.

## Step 10 Acceptance

Step 10 is done when:

- EvaluationSample, EvaluationResult, EvaluationRun, and QAFinding tables exist with the Step 10 enum constraints.
- Samplers create samples only from real persisted records and return an empty list plus explanation when no records match.
- Automated evaluators cover claim support, citation correctness, Ask answer grounding, graph path validity, scoring calibration, and source policy compliance.
- Manual review can store hybrid/manual results without overwriting automated results.
- Invalid citations, unsupported Ask answers, source policy violations, community signal as fact, graph path invalidity, confidence/signal mixing, hidden EvidenceGaps, and unsupported claims create QA findings.
- QA audit searches production paths for placeholder/fake implementation markers, direct LLM boundary risks, fake citation/graph markers, Ask-without-retrieval risks, confidence/signal mixing, mentions-as-support risk, and community signal fact-boundary risk.
- Admin APIs expose evaluation runs, samples, results, sample review, QA findings, QA audit, metrics, and metrics summary.
- Required Step 10 fixtures include valid supported claim, mentions-only evidence, community signal misclassified, Ask AI insufficient/unsupported evidence, Ask AI hallucination, fake graph path, confidence/signal mix, and source independence/source policy violation.
- Backend tests are deterministic and require no live LLM credentials.
- Docs include metrics, sampling rules, manual review form, evaluator behavior, citation correctness, hallucination definition, graph path validity, QA severity rules, and MVP thresholds.
- Frontend Evaluation Console is optional in this increment; if skipped, backend-only scope is documented.
- `docs/QA_REPORT.md` is not updated by the implementation subagent.

## Step 11 Acceptance

Step 11 is done when:

- Watchlist CRUD, WatchlistItem CRUD, preferences, matching, personalized brief, tracking endpoints, and Ask watchlist filtering work.
- Watchlist target types include `entity`, `company`, `person`, `technology`, `policy`, `paper`, `lab`, `topic`, `region`, `source`, `product`, `model`, `repo`, and `organization`.
- Match records store matched object type/id, match mode, score, and reasons.
- Broad generic keywords do not overmatch unrelated AI events.
- Personalized brief separates Confirmed Events, Rising Signals, Disputed Claims, Developing Events, EvidenceGaps, Entity Updates, Source Updates, and Ask Suggestions.
- Confirmed Events exclude weak-signal-only items.
- Rising Signals show that high signal does not mean confirmed.
- Disputed claims and open EvidenceGaps remain visible unless explicitly filtered with warnings.
- Confidence Score and Signal Score remain separate.
- Personalization does not mutate event status, claim status, evidence support type, confidence score, or signal score.
- Ask watchlist filters still require retrieved evidence and valid citations or return `insufficient_evidence`.
- Frontend watchlist and personalized brief views show match reasons, confidence/signal separation, rising-signal warnings, disputed claims, and EvidenceGaps.
- Backend and frontend tests cover critical behavior.

MVP thresholds:

- Event clustering accuracy >80%.
- Claim support accuracy >85%.
- Citation correctness >85%.
- Unsupported inference rate <10%.
- Duplicate event rate <15%.
- Weak signal overstatement, community signal as fact, Ask AI unsupported answer, and fake graph path must have 0 critical cases.

Backend work is done when:

- Models enforce canonical relationships.
- API responses match `API_CONTRACT.md`.
- Validation rejects invalid enum values and unsupported shapes.
- Tests cover core relationships and error shapes.

Frontend work is done when:

- Claims are visually separated by claim type and status.
- Evidence and source context are visible from claim and event views.
- Confidence score and signal score are separate.
- Disputed and contradicted claims are visible.
- Loading, error, and empty states exist.

Pipeline work is done when:

- Each step records input count, output count, errors, and status.
- Raw item provenance is preserved.
- Extraction, linking, contradiction, and scoring are independently testable.
- Failures are visible and retry behavior is defined.

Ask AI work is done when:

- Answers are grounded in retrieved claims, evidence, and sources.
- Citations include claim ID, evidence ID, source ID, support type, and URL.
- The system states uncertainty when evidence is insufficient or disputed.
- Tests prevent uncited material answers.

GraphRAG work is done only after:

- Evidence graph data exists.
- Claim/evidence/source relationships are validated.
- Entity and event relationships are stable.
- Baseline RAG with citations is already working.

## Step 11 Watchlist + Personalization Acceptance

Step 11 is done when:

- Watchlist CRUD, item CRUD, preferences, matching, and tracking APIs work.
- Match records include reason strings, match modes, object IDs, and relevance scores.
- Personalized brief returns Confirmed Events, Rising Signals, Disputed Claims, Developing Events, EvidenceGaps, Entity Updates, Source Updates, and Ask Suggestions.
- Confidence Score and Signal Score remain separate.
- High-signal low-confidence records are not promoted to confirmed events.
- Disputed claims and EvidenceGaps remain visible unless explicitly filtered with warning text.
- Ask AI accepts `watchlistId` without weakening evidence retrieval, citation, and insufficiency rules.
- Frontend watchlist and personalized brief views show match reasons, warnings, disputed claims, EvidenceGaps, and separate confidence/signal display.
- Backend and frontend tests pass and Step 11 final QA status is PASS.

## Step 11.5 Real Data Cutover Acceptance

Step 11.5 is done when:

- `APP_ENV`, `SEED_DEV_DATA`, `ALLOW_DEV_FIXTURES`, `REAL_INGESTION_ENABLED`, `REAL_EXTRACTION_ENABLED`, and `REAL_ASK_ENABLED` are documented and enforced.
- `scripts/seed_dev_data.py` refuses staging/production/real or real-ingestion mode and marks development rows as `seed`.
- `scripts/bootstrap_real_sources.py` registers real allowlisted sources without ingesting content.
- `RawItem`, `Event`, `Claim`, `Evidence`, `Entity`, `CommunitySignal`, and `TimelineItem` expose `dataOrigin`.
- Real ingestion writes only RawItems, marks them `real_ingestion`, and requires `REAL_INGESTION_ENABLED=true`.
- Dry-run ingestion is available and writes no RawItems.
- Production/staging intelligence queries exclude `seed` and `fixture`.
- Extraction blocks seed/fixture RawItems in production/staging and approved extraction outputs are marked `review_approved`.
- Ask excludes seed/fixture lineage in production/staging and returns insufficient evidence when no real evidence remains.
- Evaluation sampling supports `dataOrigin` and `realOnly`, and real-data trial APIs record metric snapshots without fabricated samples.
- Backend tests pass, Alembic SQL renders, and final QA status is PASS or any remaining blocked verification is explicitly documented.

## Step 12A Topic-Driven Real-Data Intelligence Acceptance

Step 12A is done when:

- A user can submit a topic such as `具身智能` and create a `TopicRun`.
- `QueryPlan` normalizes the topic, detects language, and expands it into bilingual retrieval hints without treating those hints as evidence.
- `SourcePlan` evaluates candidate sources through `SourceRegistry` and SourceUsagePolicy, blocks prohibited or unregistered sources, and records policy reasons.
- Topic ingestion uses source-aware ingestion, writes only `RawItem` records with `dataOrigin=real_ingestion`, deduplicates, and binds them through `TopicRunRawItem`.
- Topic extraction runs only on TopicRun RawItems and persists grounded Claims, Evidence, Entities, and EvidenceGaps according to existing review/source-policy rules.
- Topic scoring keeps Confidence Score and Signal Score separate and does not promote community-only signal into confirmed fact.
- Topic clustering binds relevant Events through `TopicRunEvent` without merging unrelated events due only to broad topic overlap.
- Evidence Graph and `TopicGraphView` are built from structured Event, Claim, Evidence, Source, Entity, EvidenceGap, and CommunitySignal records, never from raw-text guesses.
- Topic GraphRAG retrieves graph paths and Evidence records before answering, cites Evidence IDs, and returns insufficient evidence when citations are unavailable.
- Intelligence reports include executive summary, findings, reported claims, community signals, disputed points, EvidenceGaps, sources, timeline, graph summary, confidence/signal summaries, limitations, and citations.
- User-facing topic outputs exclude `seed` and `fixture` lineage.
- Frontend topic intelligence controls, progress/report sections, graph data display, citations, EvidenceGaps, and GraphRAG Q&A are wired to API data rather than static fake reports.
- Evaluation checks cover citation correctness, unsupported claims, community-signal-as-fact, EvidenceGap visibility, graph path validity, and seed/fixture leakage.
- Backend and frontend tests pass, Alembic SQL renders, and final QA status is PASS.
