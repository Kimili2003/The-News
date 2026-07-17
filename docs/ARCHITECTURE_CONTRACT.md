# Architecture Contract

## Product Scope

The product is an evidence-backed intelligence system for AI, robotics, and tech policy. It ingests official, government, company, academic, news, forum, social, GitHub, and database sources; extracts important claims; links those claims to evidence; and presents event-level intelligence with source type, contradiction status, confidence, signal strength, and uncertainty.

The system is event-centric and claim-centric. The first real core is:

```text
Source -> RawItem -> Event -> Claim -> Evidence -> Entity -> TimelineItem
```

Every important claim shown to users must carry claim type, claim status, evidence links, contradiction status, source type, confidence score, and uncertainty.

## Non-Goals

- Do not build a generic news aggregator.
- Do not build a generic AI news summarizer.
- Do not present community signals as verified facts.
- Do not answer Ask AI questions without citations to claims, evidence, and sources.
- Do not merge confidence score and signal score.
- Do not hide disputed or contradicted claims.
- Do not present mock data as production pipeline output.
- Do not build GraphRAG before the evidence graph data exists.

## System Modules

### Frontend

The frontend is responsible for user-facing evidence intelligence workflows:

- Dashboard views for events, weak signals, disputed claims, and developing stories.
- Event detail views separating verified facts, reported claims, community signals, opinions, inferences, predictions, and disputed claims.
- Claim detail views showing evidence, contradictions, source comparison, confidence, and uncertainty.
- Ask AI interface that displays citations for every material answer.
- Admin review surfaces for raw items, extracted claims, evidence links, pipeline jobs, and QA status.

The frontend must not infer claim truth by presentation alone. It must render backend-provided claim type, status, support type, source type, confidence score, signal score, and uncertainty.

### Backend API

The backend API is responsible for stable contracts between frontend, pipeline, database, and future agents:

- REST endpoints defined in `docs/API_CONTRACT.md`.
- Request and response validation.
- Authorization and admin boundaries when implemented.
- Read models that preserve claim/evidence/source relationships.
- Job endpoints for pipeline orchestration and observability.

The backend must not fabricate evidence links, source reliability, confidence, or pipeline outputs.

### Database

The database is responsible for canonical persistence of:

- Sources and raw items.
- Events, claims, evidence, entities, timeline items, community signals, watchlists, and watchlist items.
- Pipeline jobs and future evaluation records.

The database schema must preserve relationships needed to audit any user-facing claim:

```text
Claim -> Evidence -> Source
Claim -> Event
Event -> Entity
TimelineItem -> Event
CommunitySignal -> Event or Claim
```

### Ingestion Pipeline

The ingestion pipeline is responsible for retrieving source material and converting it into normalized raw items. It must preserve source metadata, source type, URL, timestamps, content hash, and fetch status. It must not mark raw community content as fact.

### LLM Extraction

LLM extraction is responsible for structured extraction of entities, claims, candidate events, and evidence spans from normalized raw items. It must return structured outputs with uncertainty and review status. It must not write final truth status without evidence linking and scoring.

### Evidence Linking

Evidence linking is responsible for connecting claims to evidence items and assigning support type:

- `supports`
- `contradicts`
- `mentions`
- `context`
- `primary_evidence`
- `secondary_report`

Evidence linking must preserve the exact source, URL, quoted or referenced evidence span where allowed, and extraction metadata.

### Scoring

Scoring is responsible for separate scores:

- `confidenceScore`: how well the claim or event is supported by evidence.
- `signalScore`: how strong the observable signal is, especially in community or early-warning contexts.
- `sourceReliabilityScore`: reliability of a source in context.
- `importanceScore`: estimated importance of an event.

Confidence and signal scores must never be collapsed into one score.

### RAG

RAG is responsible for Ask AI retrieval over events, claims, evidence, sources, and timeline items. Answers must cite retrieved evidence and distinguish facts from claims, signals, opinions, inferences, predictions, and disputes.

RAG must refuse or qualify answers when evidence is missing, contradictory, or insufficient.

### Future GraphRAG

GraphRAG is future-phase only. It may be designed after the system has reliable evidence graph data:

```text
Claim -> Evidence -> Source
Claim -> Event
Event -> Entity
Event -> TimelineItem
Claim -> Claim contradiction/support relationships
```

No agent may implement GraphRAG in Step 1. Future GraphRAG work may only consume already validated graph-shaped data.

### Evaluation and QA

Evaluation is responsible for sampling real persisted records, checking evidence-backed behavior, storing automated/manual/hybrid evaluation results, and surfacing QA findings. It must not fabricate samples, citations, graph paths, confidence, signal, or source policy outcomes.

Evaluation checks must preserve the core system rules:

- Mentions/context are not support.
- Secondary reports are not primary evidence.
- Community/forum/social sources can generate signals but cannot directly confirm facts.
- Confidence Score and Signal Score remain separate.
- Ask AI answers must cite retrieved claims/evidence/sources/graph paths or state insufficient evidence.
- EvidenceGaps and contradictions remain visible.

## Strict Dependency Order

1. Architecture and contracts.
2. Canonical data model and shared schemas.
3. Backend CRUD and validation for core objects.
4. Seeded demo data clearly marked as demo.
5. Frontend views based on API contracts.
6. Source ingestion and raw item normalization.
7. Deduplication and event clustering.
8. Entity extraction.
9. Claim extraction.
10. Evidence linking.
11. Contradiction detection.
12. Confidence scoring and signal scoring.
13. Timeline construction.
14. Ask AI with cited retrieval.
15. Evaluation and QA hardening.
16. Evidence graph and future GraphRAG.

## Agent Modification Rules

### All Agents

Allowed:

- Read all files.
- Add tests for owned work.
- Update owned module files.
- Propose contract changes in documentation.

Not allowed:

- Break the contracts in `docs/`.
- Present placeholder logic as production.
- Change canonical enums without updating `DATA_MODEL_CONTRACT.md`, `API_CONTRACT.md`, and tests.
- Implement GraphRAG before the evidence graph exists.
- Treat community signals as facts.

### Backend Schema Agent

Allowed directories: `backend/`, `docs/`, future `shared/`.

Forbidden without coordination: `frontend/`, `infra/`, source ingestion logic.

### Backend API Agent

Allowed directories: `backend/`, `docs/API_CONTRACT.md`, future `shared/`.

Forbidden without coordination: frontend UI components, ingestion algorithms, scoring formulas.

### Frontend Dashboard Agent

Allowed directories: `frontend/`, frontend tests, API client read models.

Forbidden without coordination: backend schema, pipeline logic, canonical enums.

### Frontend Event Detail Agent

Allowed directories: `frontend/`, frontend tests, event/claim/evidence display components.

Forbidden without coordination: backend scoring, claim extraction, evidence linking.

### Ingestion Agent

Allowed directories: `backend/`, `scripts/`, `docs/PIPELINE_CONTRACT.md`.

Forbidden without coordination: frontend, scoring formulas, Ask AI behavior.

### Claim Extraction Agent

Allowed directories: extraction services under `backend/`, extraction tests, evaluation fixtures.

Forbidden without coordination: UI truth labels, source ingestion adapters, GraphRAG.

### Evidence Linking Agent

Allowed directories: evidence linking services under `backend/`, linking tests, evaluation fixtures.

Forbidden without coordination: scoring formulas except required inputs, frontend presentation rules.

### Scoring Agent

Allowed directories: scoring services under `backend/`, scoring tests, scoring documentation.

Forbidden without coordination: extraction prompts, frontend layouts, source ingestion adapters.

### Ask AI / RAG Agent

Allowed directories: RAG services under `backend/`, Ask API implementation, Ask tests, citation tests.

Forbidden without coordination: GraphRAG, frontend design outside Ask view, extraction pipeline.

### QA Agent

Allowed directories: tests, CI, QA docs, evaluation fixtures.

Forbidden without coordination: changing product behavior to make tests pass.

### Documentation Agent

Allowed directories: `docs/`, `README.md`.

Forbidden without coordination: production code, schemas, API behavior.
