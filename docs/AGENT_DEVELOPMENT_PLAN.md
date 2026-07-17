# Agent Development Plan

## Coordination Rules

- Contracts in `docs/` are source of truth.
- Agents may work in parallel only inside assigned directories.
- Contract-changing work must update docs, implementation, and tests together.
- No agent may create fake production outputs.
- No GraphRAG implementation is allowed before validated evidence graph data exists.

## Agent Roles

### Backend Schema Agent

Assigned directories: `backend/`, future `shared/`, relevant `docs/`.

Allowed files: database models, migrations, schemas, shared type definitions, schema tests.

Forbidden files: frontend UI, ingestion adapters, scoring algorithms, Ask AI generation logic.

Required deliverables: canonical models for Source, RawItem, Event, Claim, Evidence, Entity, TimelineItem, CommunitySignal, Watchlist, and WatchlistItem.

Tests required: schema validation, enum validation, relationship integrity, migration tests when migrations exist.

Definition of done: every important claim can link to evidence and source through enforced relationships.

Integration risks: schema drift from API contract; enum drift; weak relationship constraints.

Step 2 status: initial SQLAlchemy models, Pydantic schemas, Alembic migration, PostgreSQL docker-compose, development seed script, and schema contract tests have been added. Backend Schema Agent ownership remains limited to schema foundations unless a future prompt expands scope.

### Backend API Agent

Assigned directories: `backend/`, future `shared/openapi/`, relevant `docs/`.

Allowed files: route handlers, DTOs, service interfaces, API tests.

Forbidden files: frontend rendering, source scraping logic, extraction prompts, GraphRAG.

Required deliverables: REST endpoints from `API_CONTRACT.md`.

Tests required: endpoint status codes, response shapes, validation errors, citation-related response fields.

Definition of done: frontend agents can develop against stable API shapes without guessing.

Integration risks: endpoint responses omit evidence/source context; inconsistent error shape.

### Frontend Dashboard Agent

Assigned directories: `frontend/`.

Allowed files: dashboard pages, event lists, score badges, API client use for dashboard reads, frontend tests.

Forbidden files: backend API implementation, data model enums, scoring formulas.

Required deliverables: dashboard sections for confirmed events, rising signals, disputed claims, developing events, and high-impact events.

Tests required: rendering of confidence score and signal score as separate fields; claim type labels; empty/loading/error states.

Definition of done: dashboard does not look or behave like a generic news feed.

Integration risks: treating signal score as confidence; hiding disputed claims.

Step 4 status: initial Next.js dashboard, typed API client reads, event sections, filters, score badges, source summaries, loading/error/empty states, and frontend tests have been added. Frontend Dashboard Agent ownership remains limited to read-only dashboard surfaces until a future prompt expands scope.

### Frontend Event Detail Agent

Assigned directories: `frontend/`.

Allowed files: event detail page, claim/evidence panels, timeline components, frontend tests.

Forbidden files: backend models, claim extraction, evidence linking, scoring algorithms.

Required deliverables: event detail view separating verified facts, reported claims, community signals, opinions, inferences, predictions, and disputed claims.

Tests required: grouped claim rendering, evidence list visibility, contradiction display, source badges.

Definition of done: every displayed claim has type, status, confidence, evidence count, contradiction count, and source context.

Integration risks: UI labels imply certainty; citations hidden behind summary.

Step 4 status: initial event detail page, grouped claim panels, evidence cards, source badges, timeline, related events, Ask AI placeholder, and frontend tests have been added. Frontend Event Detail Agent ownership remains limited to read-only event intelligence surfaces until a future prompt expands scope.

### Ingestion Agent

Assigned directories: `backend/`, `scripts/`, `infra/` if needed.

Allowed files: source ingestion services, raw item normalization, ingestion jobs, ingestion tests.

Forbidden files: frontend views, scoring formulas, Ask AI answer generation.

Required deliverables: source fetch job and normalized RawItem output.

Tests required: source metadata preservation, fetch failure handling, raw hash creation, source type preservation.

Definition of done: raw items are normalized with provenance and no fact claims are inferred from raw content.

Integration risks: platform terms, rate limits, incomplete provenance.

Step 5 status: source-aware ingestion, policy guard, RSS/GitHub releases/arXiv/Hacker News connectors, deferred Reddit connector, RawItem normalization, deduplication, pipeline run/step logging, and raw item admin review APIs have been added. The implementation writes pre-claim RawItems only and leaves event clustering, claim extraction, evidence linking, scoring, Ask AI, and GraphRAG to future phases.

### Source Intelligence Layer Agent

Assigned directories: `backend/`, `scripts/`, relevant `docs/`.

Allowed files: source registry models, usage policy services, independence grouping, evidence gap tracking, reliability ledger records, source conflict matrix endpoints, seed scenarios, and backend tests.

Forbidden files: ingestion fetchers, LLM extraction, scoring algorithms, Ask AI generation, GraphRAG, and frontend UI except future coordinated display work.

Required deliverables: source policy metadata, deterministic source usage evaluation, source independence records, evidence gaps, reliability ledger history, and event source conflict matrix API.

Tests required: community/forum/social non-confirmation, domain-scoped confirmation, copied source grouping, unknown independence handling, evidence gap lifecycle, reliability ledger preservation, conflict matrix classifications, and API validation.

Definition of done: future ingestion and scoring agents can determine whether a source may be fetched, whether it can generate signal, whether it can confirm a claim in scope, and whether corroboration or evidence gaps are required.

Integration risks: treating source count as link count; treating community signal as confidence; allowing source reliability outside domain scope; hiding contradictions.

Step 4A status: Source registry, usage policy service, source relationships, evidence independence groups, evidence gaps, reliability ledger, source conflict matrix endpoint, development seed scenarios, docs, and tests have been added. No ingestion, extraction, scoring, Ask AI, or GraphRAG behavior has been introduced.

### Claim Extraction Agent

Assigned directories: `backend/`, future evaluation fixtures.

Allowed files: extraction service, structured output schemas, extraction tests.

Forbidden files: frontend display logic, source fetchers, GraphRAG.

Required deliverables: candidate claims with claim type, uncertainty, extraction metadata, and event/raw item references.

Tests required: atomic claim extraction, claim type classification, no unsupported verification.

Definition of done: extracted claims are reviewable and not treated as confirmed until evidence and scoring steps run.

Integration risks: hallucinated claims, overbroad summaries, duplicate claims.

Step 6 status: source-aware extraction services, strict extraction schemas, mocked-provider tests, extraction run logs, and admin review items have been added. Claim candidates are policy-constrained and remain review-only until approval. No scoring, Ask AI, GraphRAG, or full event clustering was introduced.

### Evidence Linking Agent

Assigned directories: `backend/`, future evaluation fixtures.

Allowed files: evidence linking service, support type classification, evidence tests.

Forbidden files: frontend UI, source ingestion adapters, scoring formula ownership.

Required deliverables: evidence records linked to claim and source with support type.

Tests required: support, contradiction, mention, context, primary evidence, and secondary report cases.

Definition of done: claims have auditable evidence links and contradictions are not discarded.

Integration risks: weak mentions incorrectly marked as support; missing source metadata.

Step 6 status: evidence span validation, source-context-aware provider calls, support classification validation, reviewable evidence-link candidates, and approval-time Evidence persistence have been added. Evidence classifications use an `items` list; contradiction candidates preserve both claim/evidence sides. Evidence spans must appear in RawItem content, `mentions`/`context` are not support, secondary reports are not primary evidence, and community evidence cannot directly support facts.

### Scoring Agent

Assigned directories: `backend/`, relevant docs.

Allowed files: confidence scoring, signal scoring, source reliability scoring, scoring tests.

Forbidden files: frontend layouts, extraction prompts, ingestion adapters.

Required deliverables: separate confidence and signal scoring services.

Tests required: confidence decreases with contradictions; signal can rise without confidence rising; source type weighting.

Definition of done: confidence and signal scores are separate, explainable, and test-covered.

Integration risks: score blending; opaque formulas; community volume overtrusted.

Step 7 status: deterministic confidence scoring, signal scoring, dispute/status scoring, event score aggregation, score explanation persistence, scoring run observability, admin recompute APIs, and scoring tests have been added. Scoring remains rule-based and uses stored claims, evidence, source intelligence, community signals, contradictions, and EvidenceGaps. It does not implement Ask AI, GraphRAG, ingestion, extraction, event clustering, fake scoring output, or black-box LLM scoring.

### Event Clustering / Timeline / Lifecycle Agent

Assigned directories: `backend/`, relevant docs.

Allowed files: event candidate models, clustering services, merge guards, timeline rebuilding, lifecycle calculation, related-event detection, admin/public APIs, migrations, tests, and docs.

Forbidden files: Ask AI, GraphRAG, graph tables, speculative prediction, frontend UI unless explicitly requested, fake clustering output, and automatic confirmation from community signal alone.

Required deliverables: event candidate generation from reviewed RawItems/Claims/Evidence/Entities/source intelligence/scoring context, candidate review APIs, clustering run observability, lifecycle recomputation, timeline reconstruction, and related-event detection.

Tests required: same-event clustering, unrelated same-company non-merge, title/entity-only insufficiency, community-only weak signal, source independence limits, lifecycle confirmation/dispute rules, timeline chronology/types, candidate approval/rejection, unsafe merge guard, and APIs.

Definition of done: reviewed source-backed inputs can become admin-reviewable event candidates and approved Events without collapsing signal, confidence, evidence, and lifecycle distinctions.

Integration risks: broad company/entity over-merging, high-signal community chatter becoming fact, official source claims used outside confirmation scope, source diversity confused with source independence, and timeline rows without backing data.

Step 8A status: deterministic clustering services, event candidate/review models, clustering run logs, merge guardrails, lifecycle calculation, timeline rebuilding, related-event detection, admin/public APIs, docs, migration, and backend tests have been added. Step 8A is backend-only in this increment and does not implement Ask AI, GraphRAG, graph tables, predictions, fake clustering output, or confirmed events from community signal alone.

Step 8B status: MVP evidence graph models, migration, graph builder, node resolver, edge builder, traversal, retrieval, context builder, retrieval trace logger, admin graph build APIs, public graph retrieval APIs, docs, and backend tests have been added. Step 8B is backend-only in this increment. It builds graph data from structured records only and does not implement Ask AI answer generation, full GraphRAG, speculative inference, raw article-only graph retrieval, Neo4j migration, fake graph paths, or heavy graph visualization.

Step 9 status: Ask AI backend services, trace models, migration, API endpoints, admin run endpoints, docs, and backend tests have been added. Step 9 classifies supported questions, applies metadata filters, retrieves graph-connected evidence context, validates citations, detects insufficiency/signal-only/unsupported cases, and generates deterministic structured-context answers. It does not add frontend Ask UI, broad prediction, medical/legal/financial advice, raw article-only RAG, fake citations, fake graph paths, or free-form LLM knowledge answers.

Step 10 status: Evaluation and QA hardening backend services, models, migration, admin APIs, docs, and backend tests have been added. Step 10 samples only real persisted records, evaluates claim support, citation correctness, Ask grounding, graph path validity, scoring calibration, and source policy compliance, supports manual review results, exposes metric summaries, and records QA findings. It does not add frontend Evaluation Console UI, final QA report updates, fake samples, fake citations, fake graph paths, or live LLM evaluation.

Step 11 status: Watchlist + Personalization backend services, models, migration, public APIs, Ask AI watchlist filtering, frontend watchlist/brief views, docs, and tests have been added. Step 11 ranks and filters based on declared watchlist interests, records match reasons/scores, separates Confirmed Events from Rising Signals, surfaces Disputed Claims and EvidenceGaps, and keeps confidence_score and signal_score separate. It does not implement production notification delivery, billing, opaque recommender profiling, unsupported predictions, fake recommendations, or any personalization path that mutates event/claim/evidence truth status.

### Evidence Graph Agent

Assigned directories: `backend/app/models`, `backend/app/services/graph`, `backend/app/api/routes`, graph tests, and graph docs.

Allowed files: graph models, migrations, graph services, graph retrieval APIs, graph fixtures/tests, and related contract docs.

Forbidden files: Ask AI answer generation, frontend visualization beyond lightweight coordinated views, ingestion/extraction/scoring behavior unrelated to graph dependencies, Neo4j migration, and speculative graph inference.

Required deliverables: idempotent graph build, structured graph retrieval, trace logging, context candidates for future Ask AI, and tests proving graph semantics.

Tests required: support/contradiction/mentions/context semantics, community signal limitation, evidence gaps, source independence, related-event edge, idempotency, retrieval traces, context limitations, and APIs.

Definition of done: graph retrieval returns traceable paths from structured data and exposes limitations without generating answers.

Integration risks: graph edges inferred from raw text, mentions counted as support, community signals treated as facts, copied sources counted as independent, or retrieval paths returned without persisted traces.

### Ask AI / RAG Agent

Assigned directories: `backend/app/services/ask`, `backend/app/api/routes/ask.py`, Ask migrations/tests/docs, and `frontend/` Ask view only if coordinated.

Allowed files: question classifier, metadata filter builder, graph-augmented retriever, evidence context builder, citation validator, insufficiency detector, uncertainty builder, answer generator wrapper, Ask trace logging, Ask API, Ask tests, and coordinated docs.

Forbidden files: broad prediction engine, generic free-form summarizer, raw article-only RAG, fake citation/path generation, unrelated frontend pages, and medical/legal/financial conclusion features.

Required deliverables: cited answers grounded in retrieved graph-connected claims/evidence/sources, safe unsupported responses, insufficiency answers when evidence is inadequate, visible contradictions/EvidenceGaps/source limitations, separated confidence/signal, and Ask run/citation-validation logs.

Tests required: classifier supported/unsupported cases, filters affecting retrieval, graph paths/traces, citation acceptance/rejection, insufficiency cases, answer sections/no invented citations, API validation/unsupported response, and Ask run admin endpoints.

Definition of done: material Ask AI answers include valid citations and uncertainty, and unsupported/insufficient/signal-only cases do not fabricate answers.

Integration risks: hallucinated answers, citation laundering, ignoring filters, hiding contradictions/gaps, treating community signal as fact, and source independence overstatement.

### QA Agent

Assigned directories: tests, CI config, `docs/QA_CHECKLIST.md`, evaluation fixtures.

Allowed files: test harnesses, fixture data, contract checks, lint/type/test configuration.

Forbidden files: product behavior changes without owner coordination.

Required deliverables: checks for contract consistency, API shapes, evidence citations, score separation, and fake implementation detection.

Tests required: contract tests, API tests, frontend display tests, pipeline step tests as modules appear.

Definition of done: core evidence-backed requirements are enforced automatically where possible.

Integration risks: tests reward mock behavior; incomplete contract coverage.

Step 10 ownership note: the implementation subagent may add evaluation models/services/APIs/tests/docs, but the QA subagent owns final `docs/QA_REPORT.md` updates and final QA PASS/FAIL decisions.

Step 11 status: Watchlist and personalization models, services, APIs, Ask `watchlistId` filtering, frontend watchlist/personalized brief views, tests, migration, and docs have been added. Step 11 personalization is deterministic over stored structured records and does not change evidence status, claim status, event status, Confidence Score, or Signal Score.

Step 11 ownership note: implementation may update watchlist/personalization services, route files, frontend watchlist/brief surfaces, tests, and docs. QA owns final `docs/QA_REPORT.md` Step 11 PASS/FAIL status and must verify no personalization path upgrades signal into fact.

Step 12A status: Topic-driven real-data intelligence models, migration, `/api/topic-runs` APIs, query/source planners, topic run orchestration, report builder, topic graph view builder, scoped GraphRAG, evaluation checks, frontend intelligence panel updates, tests, and docs have been added. Step 12A uses real-ingestion RawItems and persisted structured records, excludes seed/fixture lineage from user-facing output, and records limitations instead of inventing data when live connectors or credentials are unavailable.

Step 12A ownership note: implementation may update topic intelligence models/services/routes, ingestion/extraction/scoring/graph guardrails needed for seed exclusion, frontend intelligence surfaces, tests, migrations, and docs. QA owns final Step 12A PASS/FAIL verification and must verify source policy enforcement, Evidence citations, graph path grounding, and no user-facing seed/demo leakage.

### Topic Intelligence Agent

Assigned directories: `backend/app/services/topic_intelligence`, `backend/app/api/routes/topic_runs.py`, topic intelligence models/migrations/tests/docs, and coordinated `frontend/app/intelligence`.

Allowed files: TopicRun workflow, query/source planning, topic-scoped orchestration wrappers, report generation, topic graph projections, topic GraphRAG, evaluation checks, topic API schemas, frontend topic controls/panels, and relevant contract docs.

Forbidden files: fake search results, fake citations, static fake reports, graph edges inferred from raw article text guesses, bypasses around SourceRegistry or SourceUsagePolicy, and any flow that upgrades community signal into confirmed fact.

Required deliverables: a TopicRun lifecycle from topic input through source planning, ingestion/extraction/scoring/clustering/graph/report/evaluation; graph and report APIs grounded in structured records; seed/fixture exclusion; and tests for `具身智能`.

Tests required: query expansion, source-policy skips, real-ingestion RawItem binding, seed exclusion, citations tied to Evidence, EvidenceGap visibility, graph edge semantics, GraphRAG insufficiency/citations, API endpoints, frontend rendering, and migration SQL rendering.

Definition of done: topic runs can generate grounded intelligence briefs and graph views from policy-allowed structured records, while empty or connector-limited runs expose limitations instead of fabricated intelligence.

Integration risks: live connector credential gaps, old seed/demo paths leaking through related records, broad topic overmatching, report text overstating uncited facts, and frontend graph displays hiding mentions or EvidenceGaps.

### Documentation Agent

Assigned directories: `docs/`, `README.md`.

Allowed files: architecture docs, onboarding docs, development plans, contract updates.

Forbidden files: production code unless explicitly coordinated.

Required deliverables: updated docs matching implementation and acceptance standards.

Tests required: link checks or docs consistency checks when tooling exists.

Definition of done: future agents can identify ownership, dependencies, and acceptance criteria from docs alone.

Integration risks: docs drift; ambiguous agent boundaries.
