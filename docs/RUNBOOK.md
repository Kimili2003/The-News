# Runbook — Evidence-Backed Intelligence System

This runbook covers local startup, day-to-day operations, troubleshooting, and
verification for the evidence-backed intelligence system.

## Prerequisites

- macOS or Linux
- Docker Desktop (for PostgreSQL)
- Python 3.11+ with `pip` (a `.venv` lives at the repo root)
- Node.js 20+ and npm

## Environment

The backend reads environment variables via `app.core.config.Settings`.

| Variable | Default | Effect |
|----------|---------|--------|
| `APP_ENV` | `development` | When `staging`/`production`/`real`, seed/fixture data is blocked from user-facing flows. |
| `DATABASE_URL` | `postgresql+psycopg://evidence:evidence@localhost:5432/evidence_intelligence` | Postgres URL. |
| `SEED_DEV_DATA` | dev: `true` | Allow `scripts/seed_dev_data.py` to write seed rows. |
| `ALLOW_DEV_FIXTURES` | dev/test: `true` | Allow fixtures to be loaded. |
| `REAL_INGESTION_ENABLED` | `false` | When `true`, ingestion connectors actually write `data_origin=real_ingestion` RawItems. When `false`, ingestion runs as dry-run. |
| `REAL_EXTRACTION_ENABLED` | dev/test: `true` | Whether the LLM extraction step runs. |
| `REAL_ASK_ENABLED` | `true` | Whether the Ask AI generator runs. |

Frontend reads:
| Variable | Default | Effect |
|----------|---------|--------|
| `NEXT_PUBLIC_API_BASE_URL` | empty (relative `/api/...`) | If set, the frontend issues absolute API URLs. |

## Cold start

```bash
# 1) Start PostgreSQL
cd /Users/macbookair/Desktop/THENEWS
docker compose -f infra/docker-compose.yml up -d

# 2) Activate the project's Python virtualenv
source .venv/bin/activate

# 3) Apply migrations (from an empty DB this is the only setup needed)
cd backend && alembic upgrade head && cd ..

# 4) (Optional, dev only) seed dev sources and source registry
python scripts/bootstrap_real_sources.py    # registers default sources
# python scripts/seed_dev_data.py           # ONLY for dev; never run in prod

# 5) Start the backend (terminal A)
cd backend
REAL_INGESTION_ENABLED=true uvicorn app.main:app --reload --port 8000

# 6) Start the frontend (terminal B)
cd frontend
npm install            # first time only
npm run dev            # serves http://localhost:3000
```

After the two servers come up:
- Backend health: <http://localhost:8000/health>
- OpenAPI: <http://localhost:8000/docs>
- Frontend: <http://localhost:3000>

## Run the topic intelligence workflow

### Via the UI (live single-page workspace)

1. Open <http://localhost:3000>. You land on `/workspace`.
2. (Optional) Click **⚙ LLM Provider** in the top-right to choose:
   - **Heuristic** (default, no key) — conservative quote-only extraction
   - **Anthropic (Claude)** — paste an `sk-ant-...` key
   - **OpenAI** — paste an `sk-...` key
   API keys live in your browser localStorage and in the backend process memory only; they are never written to disk on the server.
3. Type a topic (e.g. `具身智能`) and optionally a refining argument (`"scaling laws are losing relevance"`).
4. Click **Start live analysis**.
5. Watch **Live pipeline** stream every stage in real time via SSE (no polling). Counts animate as raw items / claims / evidence / graph nodes accumulate.
6. When the run reaches `completed` / `needs_review` / `partial_success`, the **Intelligence brief**, **Evidence graph** and **GraphRAG Q&A** sections appear inline.
7. In **GraphRAG Q&A**, ask follow-up questions; answers cite real Evidence records.

The legacy entry points still exist:
- `/topic-runs` — history list of all runs
- `/topic-runs/[id]` — detail view with full report, graph, Q&A tabs
- `/intelligence` — original Goal Graph relationship explorer
- `/sources` — registry + ToS status of every source
- `/admin/pipeline-runs` — step-level pipeline observability

### Via the API

```bash
# 1) Create
curl -s -X POST http://localhost:8000/api/topic-runs \
  -H 'Content-Type: application/json' \
  -d '{"topic":"具身智能"}' | jq

# 2) Start (synchronous in current build)
RUN=...  # the id returned above
curl -s -X POST http://localhost:8000/api/topic-runs/$RUN/start | jq

# 3) Inspect report
curl -s http://localhost:8000/api/topic-runs/$RUN/report | jq '.report | .title, .citations | length'

# 4) Inspect graph
curl -s http://localhost:8000/api/topic-runs/$RUN/graph | jq '.graph.nodes | length'

# 5) Ask a follow-up question against the topic graph
curl -s -X POST http://localhost:8000/api/topic-runs/$RUN/graphrag \
  -H 'Content-Type: application/json' \
  -d '{"question":"What evidence is available?"}' | jq
```

## Smoke / E2E verification

```bash
python scripts/smoke_test_app.py
```

The script exits non-zero on any failure. It checks: health endpoint, topic
run create+start, all 10 topic subroutes, report shape, citation evidence ids,
graph node types, GraphRAG response shape, seed-leakage guard.

## Inspect pipeline failures

The `TopicRun.metadata.stages` JSON field contains the audit trail for every
stage. Query it directly:

```python
from app.db.session import SessionLocal
from app.models import TopicRun
from sqlalchemy import desc

db = SessionLocal()
latest = db.query(TopicRun).order_by(desc(TopicRun.created_at)).first()
for stage in (latest.topic_metadata or {}).get("stages", []):
    if stage.get("status") in {"failed", "skipped"}:
        print(stage.get("stage"), stage.get("status"), stage.get("message"))
```

Key stage names you'll see:
- `planning` → query plan creation
- `source_planning` → SourceRegistry + SourceUsagePolicy filtering
- `ingestion` → real_fetch_sources call
- `auto_review` → safe-source auto-review rule
- `candidate_event_seed` → minimal candidate Event creation per RawItem
- `extraction` → LLM/heuristic extraction (one entry per RawItem)
- `auto_approve_review` → auto-approval of review items from trusted sources
- `scoring`, `clustering`, `graph_build`, `report`, `evaluation`

## Reset local environment

```bash
docker compose -f infra/docker-compose.yml down -v   # drops Postgres volume
docker compose -f infra/docker-compose.yml up -d
cd backend && alembic upgrade head
```

## Confirm seed data is not leaking

```bash
# Any record with data_origin in (seed, fixture) must be excluded from
# user-facing topic results. The smoke test catches this; you can also grep
# manually:
curl -s http://localhost:8000/api/topic-runs/<id>/report | grep '\[DEV SEED\]'
# should print nothing.
```

## Troubleshooting

### `500 Internal Server Error` from `/api/topic-runs/.../start`

If you see `relation "topic_runs" does not exist`, the Alembic migration
`0013_topic_intelligence` has not been applied. Run:

```bash
cd backend && alembic upgrade head
```

### `Run Topic` returns 0 claims and 0 evidence

Likely causes:
- No source has `can_confirm_facts=True` and a trusted `evidence_level` in
  `SourceRegistry`. Auto-review will skip everything. Run
  `python scripts/bootstrap_real_sources.py` and inspect with:
  `select source_type, evidence_level, can_confirm_facts from source_registry;`
- `REAL_INGESTION_ENABLED=false` and no historical RawItems are bound. Either
  set it to `true` or run a dry-run with seed data.

### Heuristic provider vs real LLM

By default the extraction pipeline uses `HeuristicLLMProvider` which quotes
the RawItem text verbatim and tags claims with `support_type=mentions` only.
**Three ways to switch to a real LLM:**

1. **In the UI** — Workspace page → ⚙ LLM Provider → choose Anthropic or
   OpenAI, paste API key, click Apply. The change takes effect for all
   subsequent extraction runs in this backend process.
2. **Via API** —

       curl -X POST http://localhost:8000/api/settings/llm-provider \
         -H 'Content-Type: application/json' \
         -d '{"provider":"anthropic","apiKey":"sk-ant-..."}'

3. **At startup** — set `ANTHROPIC_API_KEY` or `OPENAI_API_KEY`, then in
   `backend/app/main.py` call
   `set_default_provider(AnthropicLLMProvider(api_key=os.environ["ANTHROPIC_API_KEY"]))`
   under a startup event.

Required SDKs (install once):

    pip install anthropic openai

The settings endpoint reports `anthropicSdkAvailable` / `openaiSdkAvailable`
so the UI greys out unavailable options.

### Ports already in use

```bash
lsof -ti:8000 | xargs kill -9   # backend
lsof -ti:3000 | xargs kill -9   # frontend
```

### Postgres not reachable

```bash
docker compose -f infra/docker-compose.yml ps
docker compose -f infra/docker-compose.yml logs postgres
```

## Test commands

```bash
# Backend
cd backend && source ../.venv/bin/activate
python -m pytest                                     # 144 tests
python -m pytest app/tests/test_step12a_unit.py -v   # focused

# Frontend
cd frontend
npm run typecheck
npm test                # vitest, 22 tests
npm run build           # production build

# Full app smoke
python scripts/smoke_test_app.py
```
