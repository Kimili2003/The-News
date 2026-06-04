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

### Frontend Event Detail Agent

Assigned directories: `frontend/`.

Allowed files: event detail page, claim/evidence panels, timeline components, frontend tests.

Forbidden files: backend models, claim extraction, evidence linking, scoring algorithms.

Required deliverables: event detail view separating verified facts, reported claims, community signals, opinions, inferences, predictions, and disputed claims.

Tests required: grouped claim rendering, evidence list visibility, contradiction display, source badges.

Definition of done: every displayed claim has type, status, confidence, evidence count, contradiction count, and source context.

Integration risks: UI labels imply certainty; citations hidden behind summary.

### Ingestion Agent

Assigned directories: `backend/`, `scripts/`, `infra/` if needed.

Allowed files: source ingestion services, raw item normalization, ingestion jobs, ingestion tests.

Forbidden files: frontend views, scoring formulas, Ask AI answer generation.

Required deliverables: source fetch job and normalized RawItem output.

Tests required: source metadata preservation, fetch failure handling, raw hash creation, source type preservation.

Definition of done: raw items are normalized with provenance and no fact claims are inferred from raw content.

Integration risks: platform terms, rate limits, incomplete provenance.

### Claim Extraction Agent

Assigned directories: `backend/`, future evaluation fixtures.

Allowed files: extraction service, structured output schemas, extraction tests.

Forbidden files: frontend display logic, source fetchers, GraphRAG.

Required deliverables: candidate claims with claim type, uncertainty, extraction metadata, and event/raw item references.

Tests required: atomic claim extraction, claim type classification, no unsupported verification.

Definition of done: extracted claims are reviewable and not treated as confirmed until evidence and scoring steps run.

Integration risks: hallucinated claims, overbroad summaries, duplicate claims.

### Evidence Linking Agent

Assigned directories: `backend/`, future evaluation fixtures.

Allowed files: evidence linking service, support type classification, evidence tests.

Forbidden files: frontend UI, source ingestion adapters, scoring formula ownership.

Required deliverables: evidence records linked to claim and source with support type.

Tests required: support, contradiction, mention, context, primary evidence, and secondary report cases.

Definition of done: claims have auditable evidence links and contradictions are not discarded.

Integration risks: weak mentions incorrectly marked as support; missing source metadata.

### Scoring Agent

Assigned directories: `backend/`, relevant docs.

Allowed files: confidence scoring, signal scoring, source reliability scoring, scoring tests.

Forbidden files: frontend layouts, extraction prompts, ingestion adapters.

Required deliverables: separate confidence and signal scoring services.

Tests required: confidence decreases with contradictions; signal can rise without confidence rising; source type weighting.

Definition of done: confidence and signal scores are separate, explainable, and test-covered.

Integration risks: score blending; opaque formulas; community volume overtrusted.

### Ask AI / RAG Agent

Assigned directories: `backend/`, `frontend/` Ask view only if coordinated.

Allowed files: retrieval service, Ask API, citation assembly, Ask tests.

Forbidden files: GraphRAG, generic free-form summarizer, unrelated frontend pages.

Required deliverables: cited answers grounded in retrieved claims, evidence, and sources.

Tests required: no citation refusal behavior, disputed claim handling, source type filtering.

Definition of done: material Ask AI answers include citations and uncertainty.

Integration risks: hallucinated answers, citation laundering, ignoring contradictions.

### QA Agent

Assigned directories: tests, CI config, `docs/QA_CHECKLIST.md`, evaluation fixtures.

Allowed files: test harnesses, fixture data, contract checks, lint/type/test configuration.

Forbidden files: product behavior changes without owner coordination.

Required deliverables: checks for contract consistency, API shapes, evidence citations, score separation, and fake implementation detection.

Tests required: contract tests, API tests, frontend display tests, pipeline step tests as modules appear.

Definition of done: core evidence-backed requirements are enforced automatically where possible.

Integration risks: tests reward mock behavior; incomplete contract coverage.

### Documentation Agent

Assigned directories: `docs/`, `README.md`.

Allowed files: architecture docs, onboarding docs, development plans, contract updates.

Forbidden files: production code unless explicitly coordinated.

Required deliverables: updated docs matching implementation and acceptance standards.

Tests required: link checks or docs consistency checks when tooling exists.

Definition of done: future agents can identify ownership, dependencies, and acceptance criteria from docs alone.

Integration risks: docs drift; ambiguous agent boundaries.

