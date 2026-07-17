# Evidence-Backed Intelligence System

## Product Summary

This repository is the foundation for an evidence-backed intelligence system for AI, robotics, and tech policy. The system is not a normal news aggregator and not a generic AI news summarizer. Its core job is to extract important claims from multiple source types and link those claims to evidence, source metadata, contradiction status, confidence, signal strength, and uncertainty.

The product must clearly separate verified facts, reported claims, community signals, opinions, disputed claims, inferences, and predictions.

## Current Development Phase

Current phase: Step 12A, Topic-driven Real-data Intelligence Workflow.

The backend contains the initial FastAPI, SQLAlchemy, Alembic, Pydantic schema, migrations, schema contract tests, REST API endpoints for events, claims, evidence, and sources, a Step 4A source intelligence layer for source registry policy, usage evaluation, source independence, evidence gaps, reliability ledger history, and event source conflict matrices, a Step 5 source-aware ingestion foundation, a Step 6 source-aware extraction review pipeline, a Step 7 deterministic scoring layer, Step 8A event candidate clustering, Step 8B MVP evidence graph retrieval, Step 9 Ask AI, Step 10 evaluation/QA hardening, Step 11 watchlist personalization, and Step 12A topic intelligence. Step 12A adds `TopicRun`, query planning, source planning, topic-scoped ingestion/extraction/scoring/clustering/graph/report/evaluation APIs, and scoped GraphRAG for topics such as `具身智能`.

The frontend contains a Next.js dashboard, event detail view, intelligence graph/topic panel, watchlist manager, watchlist detail view, and personalized brief view wired to the backend API contract through a typed API client. Broad prediction remains out of scope. `cluster-events` and the generic `extract-claims` job intentionally return `501 Not Implemented`; Step 12A invokes the existing topic-scoped pipeline services and records limitations when live connectors or credentials are unavailable. Step 6 extraction creates review candidates only and must not be represented as confirmed intelligence while pending. Step 7 scoring uses only stored claims, evidence, source intelligence, community signals, and EvidenceGaps; Step 8A clustering creates reviewable event candidates, not automatically confirmed final events. Step 8B graph retrieval uses structured graph records only and does not infer edges from raw article text or LLM guesses. Step 9 Ask answers are deterministic locally and may use only retrieved structured context, never free-form model knowledge. Step 10 evaluation samples never create fake targets; empty datasets return empty samples with an explanation. Step 11 personalization changes ranking and filtering only; it does not alter event, claim, evidence, confidence, or signal status. Step 12A topic reports, GraphRAG answers, and graph views must cite Evidence records and exclude seed/fixture lineage.

Step 11 safety rules:

- Confidence Score and Signal Score remain separate.
- High signal can appear in Rising Signals, not as a confirmed event by personalization alone.
- Disputed claims and open EvidenceGaps remain visible unless explicitly muted with warnings.
- Watchlist and Ask AI filters restrict retrieval scope but do not create unsupported answers.
- Match records include target, matched object, match mode, score, and reasons.

Step 12A safety rules:

- Topic runs use `/api/topic-runs` and create explicit `TopicRunRawItem`, `TopicRunEvent`, and `TopicRunClaim` bindings.
- Query expansion is retrieval metadata, not evidence.
- Source planning must pass SourceRegistry and SourceUsagePolicy before fetch/use.
- Topic reports and graph views exclude `seed` and `fixture` records.
- GraphRAG answers require graph paths plus Evidence citations or return insufficient evidence.
- Community signals remain signal-only, and EvidenceGaps/disputed points remain visible.

## Repository Structure

```text
frontend/  Next.js dashboard, event detail view, typed API client, UI components, and frontend tests.
backend/   API, data model, services, pipeline jobs, and backend tests.
docs/      Source-of-truth architecture, data, API, pipeline, QA, and agent contracts.
infra/     Future local and deployment infrastructure.
scripts/   Future developer, seed, pipeline, and evaluation scripts.
```

The development-only seed script is [scripts/seed_dev_data.py](/Users/macbookair/Desktop/THENEWS/scripts/seed_dev_data.py). Seed data is hand-authored development fixture data, including Step 4A source-intelligence scenarios, Step 5 RawItem review fixtures, Step 6 reviewed extraction input fixtures, and Step 7 scoring fixtures, and must not be represented as real pipeline output. Seed rows are marked with `data_origin=seed`, and the script is blocked when `APP_ENV` is staging/production/real or `REAL_INGESTION_ENABLED=true`.

If dev seed rows were created before `data_origin` existed, run [scripts/mark_dev_data_origin.py](/Users/macbookair/Desktop/THENEWS/scripts/mark_dev_data_origin.py) after migrations to reclassify legacy `[DEV SEED]` records as `seed` so staging/production views hide them.

Real source configuration can be bootstrapped with [scripts/bootstrap_real_sources.py](/Users/macbookair/Desktop/THENEWS/scripts/bootstrap_real_sources.py). This creates source registry rows only and does not ingest content.

Real data cutover flags:

- `APP_ENV`: defaults to `development`; staging/production/real modes block development seed data.
- `REAL_INGESTION_ENABLED`: defaults to `false`; `fetch-sources` can write RawItems only when this is explicitly true.
- `POST /api/admin/jobs/fetch-sources/dry-run` or `{"dryRun": true}` runs ingestion policy/fetch/normalization reporting without writing RawItems.

## Backend Commands

From the repository root:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -e 'backend[dev]'
cd backend
../.venv/bin/python -m pytest
../.venv/bin/python -m alembic upgrade head --sql
```

Run the backend API:

```bash
.venv/bin/python -m uvicorn app.main:app --app-dir backend --reload --port 8000
```

## Frontend Commands

From `frontend/`:

```bash
npm install
npm run test
npm run typecheck
npm run build
npm run dev
```

The frontend reads API data from `NEXT_PUBLIC_API_BASE_URL` when set, otherwise it defaults to `http://localhost:8000/api`.

To run the app locally, start the backend on port 8000 and the frontend on port 3000, then open [http://localhost:3000](http://localhost:3000).

The relationship graph lives in the frontend intelligence page at [http://localhost:3000/intelligence](http://localhost:3000/intelligence). The general goal graph API is `GET /api/intelligence/graph?goal=...`; the topic-scoped relationship graph is `GET /api/topic-runs/:id/graph`, with paths at `GET /api/topic-runs/:id/graph/paths`.

Existing product notes remain at the repository root:

- `evidence_intelligence_product_design.md`
- `开发流程.md`

## How Agents Should Use the Docs

Before making code changes, every Codex agent must read the relevant contract files in `docs/`:

- `docs/ARCHITECTURE_CONTRACT.md`
- `docs/DATA_MODEL_CONTRACT.md`
- `docs/API_CONTRACT.md`
- `docs/PIPELINE_CONTRACT.md`
- `docs/AGENT_DEVELOPMENT_PLAN.md`
- `docs/DEFINITION_OF_DONE.md`
- `docs/QA_CHECKLIST.md`
- `docs/EVALUATION.md`

Agents should work only inside their assigned directories and must update contracts, implementation, and tests together when changing shared behavior.

## Source of Truth Warning

The documents in `docs/` are the source of truth for this project. Do not implement features that contradict them. Do not present mock data, placeholder logic, or speculative outputs as production evidence-backed intelligence.
