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

Responsibility: consult `SourceRegistry` and `SourceUsagePolicy` before fetching or storing source data, then retrieve allowed content while preserving source URL, source type, timestamps, fetch status, and provenance.

Failure mode: unavailable source, rate limit, blocked request, malformed response, or terms violation risk.

Retry behavior: retry transient failures with backoff; do not retry permanent validation or authorization failures automatically.

Minimum evaluation requirement: verify each fetched item has source ID, URL, fetched timestamp, source type, registry policy, allowed ingestion method, and non-prohibited ToS risk.

Source intelligence gate:

- Sources with `tosRiskLevel=prohibited` must not be ingested.
- Community, forum, and social sources may generate signals but must not directly confirm facts.
- News and secondary reports require corroboration before confirmed claim status.
- Number of links must not be treated as number of independent sources; ingestion must preserve source identity for later independence grouping.

Step 5 implementation status:

- `POST /api/admin/jobs/fetch-sources` runs source-aware ingestion for registered, policy-allowed sources.
- Sources missing `SourceRegistry`, sources with `tosRiskLevel=prohibited`, and sources with unsupported ingestion methods are skipped and logged.
- RSS, GitHub releases, arXiv, and Hacker News connectors normalize mocked/testable payloads through connector interfaces.
- Reddit ingestion is explicitly deferred and returns a skipped connector result until API credentials and terms review are available.
- Ingestion writes only `RawItem` records and pipeline logs. It does not create claims, evidence, confirmed events, confidence scores, Ask AI answers, or GraphRAG data.
- Real ingestion writes require `REAL_INGESTION_ENABLED=true`. Without it, `fetch-sources` records a failed guard run and returns `REAL_INGESTION_DISABLED`.
- Ingestion dry-runs are available through `dryRun=true` or `/api/admin/jobs/fetch-sources/dry-run`; they store pipeline run/step reports, including would-insert counts, without writing RawItems.

### 2. Raw Document Normalization

Input: fetched source payloads.

Output: `RawItem` records.

Responsibility: normalize title, text/snippet, author, published time, language, canonical URL, hashes, and metadata.

Failure mode: unsupported content type, missing title, unreadable body, invalid encoding.

Retry behavior: retry only when source content fetch was incomplete; otherwise mark normalization failure.

Minimum evaluation requirement: normalized raw items must preserve source provenance and content hash.

Step 5 implementation status:

- Normalized `RawItem` records preserve `sourceId`, `sourceType`, `url`, `canonicalUrl`, `fetchedAt`, `publishedAt`, `rawHash`, `contentHash`, review status, and ingestion metadata.
- Normalized real-ingestion `RawItem` records use `dataOrigin=real_ingestion` and include origin metadata for admin review.
- Forum and social RawItems include metadata marking them as signal-only boundaries.

### 3. Deduplication

Input: `RawItem` records.

Output: duplicate groups or unique raw items.

Responsibility: identify duplicate or near-duplicate material using URL canonicalization, content hash, title similarity, source/time window, and entity overlap when available.

Failure mode: false duplicates or missed duplicates.

Retry behavior: deterministic rerun allowed after algorithm or threshold changes.

Minimum evaluation requirement: maintain test examples for exact duplicates, syndicated articles, and distinct articles with similar titles.

Step 5 implementation status:

- Canonical URL, raw hash, and content hash exact duplicates are not inserted twice.
- Similar-title candidates are surfaced for admin review instead of being silently merged.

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

Step 6 implementation status:

- Entity extraction runs only through `LLMProvider.extract_entities(raw_item, source_context)`.
- LLM outputs are validated against strict Pydantic schemas before review items are created.
- Every entity candidate includes `name`, prompt-scoped `entityType`, `aliases`, `evidenceSpan`, and `confidence`; the span must be present in the RawItem title, snippet, or raw text.
- Entity approval resolves names case-insensitively and links to an associated event when the RawItem already has one.

### 6. Claim Extraction

Input: normalized raw items, candidate events, and entities.

Output: candidate `Claim` records with claim type, uncertainty, and extraction metadata.

Responsibility: extract specific statements that can be evaluated against evidence.

Failure mode: summary masquerading as claim, unsupported inference, duplicated claim, wrong claim type.

Retry behavior: rerun with versioned extraction prompt/model; preserve extraction metadata.

Minimum evaluation requirement: human or fixture review that extracted claims are atomic, typed, and not presented as verified before evidence linking.

Step 6 implementation status:

- Claim extraction runs only through `LLMProvider.extract_claims(raw_item, source_context, extracted_entities)`.
- Candidates include `text`, `claimType`, `evidenceSpan`, `entities`, `assumptions`, `sourceGrounded`, and `confidence`; they require evidence spans unless explicitly marked as inference with assumptions.
- News sources are downgraded to `reported_claim`, and opinions/predictions cannot be saved as confirmed facts.
- SourceRegistry and SourceUsagePolicy constrain claim type/status before review.
- Community/forum/social sources are downgraded to signal/reported boundaries and cannot create verified facts.
- GitHub release activity is constrained to repository activity and does not confirm market adoption.
- Academic paper evidence is constrained to research/benchmark scope and does not confirm deployment.
- Extracted claims remain `ExtractionReviewItem` candidates until admin approval.

### 7. Evidence Linking

Input: candidate claims, raw items, sources, and evidence spans.

Output: `Evidence` records connected to `Claim` and `Source`.

Responsibility: assign support type and connect claim to source-backed material.

Failure mode: weak mention labeled as support, missing contradiction, incorrect source link, unverifiable span.

Retry behavior: rerun with versioned linker; never overwrite reviewed links without audit in future phases.

Minimum evaluation requirement: sampled evidence links must be checked for whether they actually support, contradict, mention, or contextualize the claim.

Step 6 implementation status:

- Evidence span extraction and support classification run only through `LLMProvider` methods. Support classification returns an `items` list with `claimText`, `evidenceSpan`, `supportType`, `directness`, `explanation`, and `confidence`.
- Evidence spans must exist in the RawItem and are length-bounded for review.
- `mentions` and `context` are never treated as support.
- Secondary reports are not primary evidence.
- Community/forum/social evidence may support signal/discussion only.
- Evidence approval requires a matching approved claim and persists the raw item/source/claim/support-type link.

### 8. Contradiction Detection

Input: claims and linked evidence.

Output: contradiction relationships, contradiction counts, disputed statuses.

Responsibility: detect conflicting claims or evidence and mark disputed/contradicted states.

Failure mode: disagreement missed, opinion mistaken for contradiction, temporal update mistaken for contradiction.

Retry behavior: rerun after evidence changes or scoring changes.

Minimum evaluation requirement: fixture set must include direct contradiction, partial contradiction, and non-contradictory context.

Step 6 implementation status:

- Contradiction detection runs only through `LLMProvider.detect_contradictions(claims, evidence_items, event_context)`.
- Contradiction candidates use `claimA`, `claimB`, `evidenceA`, `evidenceB`, `contradictionType`, `explanation`, and `confidence`.
- Contradictions are review candidates and remain visible without automatically marking a claim false.
- Approval creates safe review metadata/evidence-gap state for human adjudication.

### Step 6 Extraction Review Boundary

- `POST /api/admin/raw-items/{id}/run-extraction` requires a reviewed or event-associated RawItem.
- Extraction outputs are stored as `ExtractionReviewItem` records with `pending` status.
- Rejected or revision-requested candidates do not persist final `Claim`, `Evidence`, or `Entity` records.
- Evidence gaps are created for community-only signals, secondary-only reports, missing official/primary evidence, missing independence, missing contradiction checks, and benchmark/source-support gaps.
- No confidence scoring, signal scoring, Ask AI, GraphRAG, or full event clustering is implemented in Step 6.

### 9. Confidence Scoring

Input: claims, evidence, support types, contradictions, source reliability, and review status.

Output: `confidenceScore` for claims and events.

Responsibility: estimate evidence-backed confidence separately from signal strength.

Failure mode: community volume inflates confidence, contradictions ignored, weak evidence overweighted.

Retry behavior: rerun scoring deterministically when inputs or formula version changes.

Minimum evaluation requirement: tests must prove confidence decreases with contradictions and does not increase from volume alone.

Step 7 implementation status:

- Confidence scoring is deterministic and rule-based in `backend/app/services/scoring/confidence_scorer.py`.
- Components are `primarySourceScore`, `independentSourceScore`, `sourceReliabilityScore`, `evidenceDirectnessScore`, `recencyScore`, `contradictionPenalty`, and `evidenceGapPenalty`.
- SourceRegistry policy, evidence support type, source reliability ledger entries, source independence groups/root-source relationships, contradictions, and open EvidenceGaps influence confidence.
- `mentions` and `context` never increase support. Secondary-report-only claims are capped. Community-only claims cannot reach high confidence. Open blocking EvidenceGaps cap confidence. Prediction/opinion claims cannot become confirmed facts. Official contradictions prevent confirmed status.

### 10. Signal Scoring

Input: community signals, volume, velocity, source type, GitHub/forum/social activity, and event context.

Output: `signalScore` for events and `volumeScore`/`credibilityScore` for community signals.

Responsibility: measure early attention or momentum without claiming factual confirmation.

Failure mode: signal displayed as fact, spam inflates score, source reliability confused with volume.

Retry behavior: rerun with bounded time windows and spam filters.

Minimum evaluation requirement: tests must prove signal score remains separate from confidence score.

Step 7 implementation status:

- Signal scoring is deterministic and separate in `backend/app/services/scoring/signal_scorer.py`.
- Components are `communityVolume`, `growthRate`, `entityImportance`, `crossPlatformPresence`, `noveltyScore`, and `credibilityHint`.
- Community discussion can raise signal and low-confidence/high-signal states are intentionally visible.
- Signal does not modify confidence and does not upgrade claim status to confirmed.

### Step 7 Scoring Boundary

- Dispute scoring sets claim status from stored support, contradiction, source policy, and EvidenceGap state. `confirmed` requires strong policy-valid support and no major contradiction. `disputed` requires meaningful support and contradiction. `false` is rare and requires strong policy-valid contradiction plus weak support.
- Score explanations are persisted for claims and events with target type/id, confidence score/band, signal score/band, status, components, reasons, limitations, and EvidenceGaps.
- Event aggregation updates event confidence, signal, status, and importance from claim scores and community signal while keeping confidence and signal separate. Mostly community/high-signal low-confidence events become `weak_signal` or `developing` where applicable.
- Scoring runs and scoring run steps are observable under admin APIs. Storage reuses existing pipeline status enums and exposes prompt aliases such as `success` and `partial_success`.
- Step 7 does not implement Ask AI, GraphRAG, ingestion, extraction, event clustering, fake scoring results, or black-box LLM scoring.

### 11. Timeline Construction

Input: events, claims, evidence, source timestamps, and raw item publish times.

Output: `TimelineItem` records.

Responsibility: build a dated sequence of event evolution with supporting source references where possible.

Failure mode: wrong chronology, unsourced timeline item, timezone error.

Retry behavior: rerun after evidence or timestamp corrections.

Minimum evaluation requirement: timeline items must have `happenedAt`, event ID, confidence score, and source/claim/evidence reference when available.

Step 8A implementation status:

- Timeline rebuilding is implemented in `backend/app/services/timeline/timeline_builder.py`.
- Generated timeline items use `timelineType` values for `first_seen`, `community_signal`, `media_report`, `official_statement`, `confirmation`, `denial`, `contradiction`, `follow_up`, `status_change`, and `evidence_gap_update` where backing data exists.
- Timeline rebuilding deletes and recreates generated timeline rows for known Step 8A types while leaving unrelated/manual timeline rows untouched.
- Timeline items include source, raw item, claim, evidence, confidence, and chronological timestamps when those references are available.

### Step 8A Event Clustering Boundary

- Event candidate generation is deterministic and uses reviewed RawItems, approved Claims, Evidence, Entities, SourceRegistry policy, source type, source relationships/evidence independence, confidence/signal scores, category hints, and time windows.
- Clustering uses title/text similarity, claim similarity, entity overlap, source diversity, source independence, time proximity, and category match.
- Candidate generation creates `EventCandidate` records with `pending` review status. It does not automatically create confirmed production Events.
- Single reviewed items may become candidates, but community-only candidates are limited to `weak_signal`.
- High community signal never confirms an event.
- Official/company/government sources can strengthen a candidate only within policy-valid confirmation scope; generation still requires admin review.
- Broad shared company/entity overlap, title similarity alone, or entity overlap alone is insufficient to cluster unrelated items.
- Distant time windows require strong claim and entity overlap.
- The merge guard blocks unsafe merges for broad shared entity only, unrelated claims, too-broad windows without overlap, community signal plus different official fact, and insufficient source/evidence relation.
- Related-event detection uses real shared entities, claim similarity, shared sources, and continuation signals; it does not fabricate related events.
- Step 8A does not implement Ask AI, GraphRAG, graph tables, predictions, unsupported event merging, or confirmed events from community signal alone.

### Step 8B Evidence Graph Boundary

Input: persisted structured records from previous phases: Events, Claims, Evidence, Sources, Entities, TimelineItems, CommunitySignals, EvidenceGaps, SourceRegistry records, SourceRelationships, and source independence groups. Approved or merged EventCandidate outputs are included only through their resulting production Event/Claim/EventItem/Entity records.

Output: `GraphNode`, `GraphEdge`, `GraphBuildRun`, and `GraphRetrievalTrace` records plus graph retrieval response payloads.

Responsibility: create a traceable structured graph for retrieval and future graph-augmented Ask AI context assembly.

Failure mode: unsupported graph edge from raw text, mentions counted as support, community signal treated as factual confirmation, source copies counted as independent, retrieval without trace.

Retry behavior: graph build is idempotent and may be rerun after structured records change. Retrievals are logged with trace rows.

Minimum evaluation requirement: tests must prove graph nodes/edges are created from real structured records, builds are idempotent, retrieval paths are traceable, and unsupported/insufficient data returns limitations.

Step 8B implementation status:

- Graph build is implemented in `backend/app/services/graph/graph_builder.py`.
- Node resolution and edge creation are implemented in `graph_node_resolver.py` and `graph_edge_builder.py`.
- Traversal, retrieval, context assembly, and trace logging are implemented in `graph_traversal.py`, `graph_retrieval.py`, `graph_context_builder.py`, and `graph_trace_logger.py`.
- Support/contradiction/mentions/context semantics follow stored `Evidence.support_type`.
- Community signal paths are represented with an explicit cannot-confirm-fact limitation.
- Source relationships are represented as derived or independent source edges.
- Evidence gaps are represented as claim-to-gap paths.
- Related event edges are based on Step 8A structured related-event detection.
- Step 8B does not implement Ask AI answer generation, full GraphRAG, speculative inference, Neo4j migration, graph visualization, or LLM-invented graph edges.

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

Step 9 implementation status:

- Ask classification, filter building, graph-augmented retrieval, evidence context building, citation validation, insufficiency detection, uncertainty building, deterministic answer generation, Ask run logging, Ask APIs, admin Ask run APIs, migration, docs, and backend tests have been added.
- Supported query types are `claim_support_check`, `contradiction_check`, `source_comparison`, `related_event_lookup`, `entity_event_history`, `evidence_gap_explanation`, `community_signal_trace`, `event_summary_with_evidence`, `confidence_explanation`, and `signal_explanation`.
- Unsupported query types are `unsupported_prediction`, `financial_advice`, `medical_advice`, `legal_conclusion`, `personal_judgment`, `unsupported_fact_claim`, and `raw_speculation`.
- Retrieval uses Step 8B graph retrieval and graph context building, then hydrates persisted Evidence, Claims, Sources, SourceRegistry policies, EvidenceGaps, source independence notes, ScoreExplanations, TimelineItems, and graph paths.
- Metadata filters affect retrieval and citation context: source type, evidence level, claim status/type, entity, event/claim/source IDs, date range, minimum confidence/signal, community/disputed inclusion, primary-evidence requirement, and independent-source requirement.
- Citation validation rejects mentions/context support, citations outside retrieved graph paths, policy-invalid sources, and evidence text that does not ground the retrieved claim.
- Insufficient evidence, signal-only, disputed, and unsupported answers are successful controlled outcomes.
- Local and test generation is deterministic template generation using structured context only. No live LLM credentials or free-form world knowledge are required.
- Step 9 is backend/API/docs only in this increment; no frontend Ask UI was added.

### Step 10 Evaluation System + QA Hardening

Input: persisted Events, Claims, Evidence, Sources, SourceRegistry policy, SourceUsagePolicy behavior, SourceRelationships, EvidenceIndependenceGroups, EvidenceGaps, ScoreExplanations, graph retrieval traces, Ask runs, and Ask evidence usage logs.

Output: `EvaluationSample`, `EvaluationResult`, `EvaluationRun`, and `QAFinding` records plus admin APIs and metric summaries.

Responsibility: create real-record evaluation samples, run deterministic automated evaluators, support manual review, expose QA findings, and make fake/unsupported intelligence implementation defects visible.

Failure mode: fabricated samples, fake citations, graph paths that do not point to persisted graph records, community sources treated as factual confirmation, confidence/signal mixing, unsupported Ask conclusions, hidden EvidenceGaps or contradictions.

Retry behavior: evaluation sampling/runs are deterministic over current persisted data and may be rerun after data or evaluator changes. Manual reviews are preserved as separate `manual` results.

Minimum evaluation requirement: no fake samples; every generated sample references a real stored target. Empty datasets return empty samples with an explanation.

Step 10 implementation status:

- Evaluation tables are modeled and migrated: `evaluation_samples`, `evaluation_results`, `evaluation_runs`, and `qa_findings`.
- Samplers select real recent Events, Claims, Evidence, Ask runs, graph traces, low-confidence/high-signal claims, disputed claims, claims with open EvidenceGaps, community-signal claims, mentions evidence, and secondary-report evidence.
- Automated evaluators check claim support semantics, citations, Ask answer grounding, graph retrieval path validity, scoring calibration, and source policy compliance.
- Evaluators create QA findings for invalid citations, unsupported claims, community signal as fact, source policy violations, fake graph paths, Ask hallucination, and confidence/signal mixing.
- The QA audit scans production paths for placeholder/fake implementation markers, direct LLM boundary risks, fake citation/graph markers, confidence/signal mixing markers, mentions-as-support risk, and community-signal fact-boundary risk.
- Step 10 is backend/API/docs only in this increment; no frontend Evaluation Console was added.

Required metrics:

- Event clustering: `event_clustering_accuracy`, `duplicate_event_rate`, `false_merge_rate`, `related_event_precision`.
- Claim extraction: `claim_extraction_precision`, `claim_grounding_rate`, `unsupported_claim_rate`, `community_signal_misclassification_rate`, `opinion_as_fact_rate`, `prediction_as_confirmed_rate`.
- Evidence support: `claim_support_accuracy`, `evidence_span_correctness`, `support_type_accuracy`, `mentions_as_support_rate`, `context_as_support_rate`, `secondary_as_primary_rate`.
- Citation: `citation_correctness`, `citation_supports_answer_claim`, `citation_in_retrieved_path`, `invalid_citation_rate`.
- Ask: `hallucination_rate`, `insufficient_evidence_correctness`, `uncertainty_visibility_rate`, `contradiction_visibility_rate`, `evidence_gap_visibility_rate`, `unsupported_answer_rate`.
- Scoring: `confidence_calibration`, `signal_confidence_separation`, `high_signal_low_confidence_correctness`, `community_only_high_confidence_rate`, `evidence_gap_penalty_correctness`.
- Graph: `graph_path_validity`, `evidence_path_completeness`, `graph_trace_completeness`, `fake_graph_path_rate`, `raw_article_only_graph_usage_rate`.
- Source policy: `source_policy_compliance`, `community_source_fact_confirmation_violation_rate`, `source_independence_count_accuracy`, `prohibited_source_ingestion_rate`.

MVP thresholds:

- Event clustering accuracy >80%.
- Claim support accuracy >85%.
- Citation correctness >85%.
- Unsupported inference rate <10%.
- Duplicate event rate <15%.
- Weak signal overstatement, community signal as fact, Ask AI unsupported answer, and fake graph path must have 0 critical cases.

### Step 9 Ask AI Boundary

- Ask AI must not answer from free-form LLM knowledge, raw article-only RAG, fake citations, fake graph paths, unsupported predictions, or legal/medical/financial conclusions.
- Mentions and context evidence may be shown as retrieved context but cannot support a factual direct answer.
- EvidenceGaps, source policy limitations, source independence limitations, contradictions, confidence, and signal must remain visible.
- Community signals are signals, not facts, unless the question is explicitly about the existence of community discussion.

### Step 11 Watchlist + Personalization

Input: stored Watchlists, WatchlistItems, Events, Claims, Evidence, Entities, Sources, EvidenceGaps, graph relationships, score explanations, source policy, and Ask retrieval filters.

Output: watchlist match records, personalized brief sections, watchlist tracking views, and Ask AI retrieval narrowed by watchlist scope.

Responsibility: rank evidence-backed intelligence based on declared user interests while preserving the underlying evidence contract.

Failure mode: broad keyword overmatch, hidden EvidenceGaps, hidden contradictions, high signal presented as high confidence, community signal displayed as fact, or Ask answering without retrieved evidence.

Retry behavior: watchlist matching is deterministic and can be recomputed without altering event/claim/evidence status.

Minimum evaluation requirement: tests must prove watchlist CRUD, match reasons/scores, broad-keyword non-overmatch, confirmed/rising/disputed/gap section separation, confidence/signal separation, and Ask insufficient-evidence behavior under watchlist filters.

Step 11 implementation status:

- Watchlist CRUD, item CRUD, preferences, deterministic match persistence, personalized brief generation, tracking endpoints, Ask watchlist filters, frontend watchlist/brief pages, tests, migration, and documentation have been added.
- Matching covers event entities, claim entities, entity aliases, source IDs/names, evidence source relationships, graph-neighborhood source context, and cautious keyword matching.
- Personalized brief sections are `confirmedEvents`, `risingSignals`, `disputedClaims`, `developingEvents`, `evidenceGaps`, `entityUpdates`, `sourceUpdates`, and `askSuggestions`.
- Ranking factors include match score, confidence score, signal score, importance, recency, section type, dispute state, and evidence gap visibility.
- High signal can rank in Rising Signals, not Confirmed Events.
- Disputed claims remain disputed and EvidenceGaps remain visible unless explicitly filtered with warnings.
- Ask AI accepts a watchlist filter, but still retrieves structured evidence/graph context and returns `insufficient_evidence` when no valid evidence is available.

Step 11 boundary:

- Personalization must not mutate `Event.status`, `Claim.status`, `Evidence.supportType`, `confidenceScore`, or `signalScore`.
- Watchlist match score is relevance, not evidence confidence.
- Ask suggestions are generated from stored matched records only and are not conclusions or predictions.

### Step 11.5 Real Data Cutover Safeguards

- `APP_ENV` defaults to `development`; staging/production/real environments and `REAL_INGESTION_ENABLED=true` block `scripts/seed_dev_data.py`.
- Seed/development fixture rows are stamped with `dataOrigin=seed`; test-only fixtures may use `dataOrigin=fixture`.
- `RawItem`, `Event`, `Claim`, `Evidence`, `Entity`, `CommunitySignal`, and `TimelineItem` carry `dataOrigin`.
- `scripts/bootstrap_real_sources.py` may create/update real `Source` and `SourceRegistry` rows, but it never fetches or stores raw source content.
- Real extraction cannot run on `seed` or `fixture` RawItems, and pre-existing seed/fixture extraction review candidates cannot be approved into final intelligence records.
- Ask AI excludes seed/fixture claims, evidence, raw-item lineage, and events from retrieval and citation context.

Step 11.5 real-data startup:

```bash
cd /Users/macbookair/Desktop/THENEWS && brew services start postgresql@14 && (cd backend && ../.venv/bin/python -m alembic upgrade head) && .venv/bin/python scripts/mark_dev_data_origin.py && .venv/bin/python scripts/bootstrap_real_sources.py && APP_ENV=staging REAL_INGESTION_ENABLED=false REAL_EXTRACTION_ENABLED=false REAL_ASK_ENABLED=true .venv/bin/python -m uvicorn app.main:app --app-dir backend --port 8000
```

Run the frontend in a second terminal:

```bash
cd /Users/macbookair/Desktop/THENEWS/frontend && npm run dev
```

Real write mode requires an explicit ingestion flag:

```bash
cd /Users/macbookair/Desktop/THENEWS && APP_ENV=staging REAL_INGESTION_ENABLED=true .venv/bin/python -m uvicorn app.main:app --app-dir backend --port 8000
```

Do not run `scripts/seed_dev_data.py` for real-data cutover. Use `POST /api/admin/jobs/fetch-sources/dry-run` first, review RawItems, then enable real ingestion only when the source allowlist and policy registry are correct.

### Step 12A Topic-Driven Intelligence

Input: topic string, persisted Events, Claims, Evidence, RawItems, Sources, Entities, SourceRegistry records, and SourceUsagePolicy behavior.

Output: `TopicRun`, `QueryPlan`, `SourcePlan`, `TopicRunRawItem`, `TopicRunEvent`, `TopicRunClaim`, `IntelligenceReport`, and `TopicGraphView` records.

Responsibility: expand the topic, evaluate candidate sources through SourceRegistry/SourceUsagePolicy, exclude seed/fixture lineage, bind only policy-allowed structured records through explicit TopicRun link tables, and produce report/graph projections from those grounded records.

Boundary: live ingestion and extraction are connector/orchestrator interfaces. If no configured connector exists, topic runs must record the limitation and never invent RawItems, Claims, Evidence, report findings, or graph edges.

Minimum evaluation requirement: tests must prove `具身智能` query expansion, source-policy skips, seed exclusion, and report/graph grounding in persisted structured records.
