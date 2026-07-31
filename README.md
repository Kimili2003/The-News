<p align="center">
  <img src="frontend/public/og.png" alt="THENEWS — Evidence Intelligence" width="100%">
</p>

<h1 align="center">THENEWS</h1>

<p align="center">
  <strong>Turn a live topic search into a traceable intelligence brief.</strong><br>
  Follow every claim back to evidence, surface contradictions, and explore the
  result as a knowledge graph.
</p>

<p align="center">
  <a href="https://github.com/Kimili2003/The-News/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/Kimili2003/The-News/actions/workflows/ci.yml/badge.svg"></a>
  <a href="LICENSE"><img alt="MIT License" src="https://img.shields.io/badge/license-MIT-17403a.svg"></a>
  <img alt="Python 3.11+" src="https://img.shields.io/badge/python-3.11%2B-315b72.svg">
  <img alt="Next.js 15" src="https://img.shields.io/badge/Next.js-15-111111.svg">
</p>

THENEWS is an open-source, local-first research workspace for questions where
a conventional feed or one-shot AI summary is not enough:

> What is known? Who reported it? What supports it? What conflicts with it?
> What remains uncertain?

It searches selected public sources at analysis time, preserves provenance,
extracts claims and evidence, records disputes and gaps, and turns the result
into both a readable report and a traversable evidence graph.

> [!WARNING]
> THENEWS is currently a local, single-operator research preview. The API does
> not yet provide authentication, authorization, tenant isolation, or
> production-grade rate limiting. Do not expose it directly to the public
> internet. See [Security](#security) before deploying it.

## The 60-second tour

1. Enter a topic or research question.
2. Choose the source categories that fit the question.
3. Watch collection and analysis advance live, connector by connector and
   stage by stage.
4. Read the resulting brief, inspect citations, and traverse the evidence
   graph.
5. Reopen any saved run from History without repeating the search.

Live progress uses Server-Sent Events, so a slow provider no longer leaves the
interface looking frozen. Collection and analysis are explicit, independently
retryable phases; reconnecting the browser does not start duplicate work.

## What it provides

- **Collection** — plan a topic search, select allowed source categories,
  collect source material, preserve provenance, and deduplicate results.
- **Information analysis** — extract entities, claims, evidence spans,
  disagreements, confidence, signal strength, and open evidence gaps.
- **History** — keep previous topic runs so reports and their evidence can be
  revisited instead of disappearing after a session.
- **Evidence graph** — connect topics, events, claims, entities, sources, and
  evidence into explainable paths.
- **Grounded answers** — retrieve topic-scoped graph context and return a cited
  answer, or explicitly report that the available evidence is insufficient.
- **Source-aware reasoning** — distinguish primary evidence, secondary
  reporting, community signals, opinion, inference, and prediction.

The web interface focuses on the three core workflows: start an analysis,
observe collection and analysis progress, and reopen past reports.

## How it works

```mermaid
flowchart LR
    Topic["Topic or question"] --> Plan["Query and source planning"]
    Plan --> Collect["Policy-aware collection"]
    Collect --> Raw["Raw items with provenance"]
    Raw --> Extract["Entity, claim, and evidence extraction"]
    Extract --> Review["Validation and review policy"]
    Review --> Score["Confidence, signal, disputes, and gaps"]
    Review --> Cluster["Event clustering"]
    Score --> Graph[("Evidence graph")]
    Cluster --> Graph
    Graph --> Report["Intelligence report"]
    Graph --> Retrieve["Scoped GraphRAG retrieval"]
    Retrieve --> Answer["Cited answer or insufficient evidence"]
```

### RAG and GraphRAG design

THENEWS uses structured, evidence-first retrieval rather than asking a model to
answer from general knowledge:

1. **Scope retrieval** to the selected topic and permitted source metadata.
2. **Traverse the graph** across events, claims, entities, sources, evidence,
   support, contradiction, and related-event edges.
3. **Assemble context** from stored evidence and the graph paths that connect
   it to the question.
4. **Generate a bounded response** with citations and uncertainty.
5. **Fail safely** with an insufficient-evidence result when the stored graph
   cannot support an answer.

Query expansion helps discovery; it is not evidence. Likewise, an LLM-generated
claim does not become verified merely because a model produced it.

## Technology

- **Frontend:** Next.js 15, React 19, TypeScript
- **Backend:** FastAPI, SQLAlchemy, Pydantic, Alembic
- **Database:** PostgreSQL 16 with the pgvector image
- **Testing:** Pytest and Vitest

## Quick start

### Docker (recommended)

With Docker and Docker Compose installed:

```bash
cp .env.example .env
docker compose up --build
```

Open <http://127.0.0.1:3000>. The stack applies migrations before starting the
API, waits for healthy dependencies, runs application containers as
non-root users, and publishes every service on the loopback interface only.

Real-time external search is opt-in because submitted topics leave your
machine. After reviewing [Real-time external search](#real-time-external-search),
start the same stack with:

```bash
REAL_INGESTION_ENABLED=true docker compose up --build
```

No hosted LLM key is required for the default heuristic analysis path. Stop
the stack with `docker compose down`; add `--volumes` only when you explicitly
want to delete the local PostgreSQL data.

If port `5432` is already used by another PostgreSQL instance, choose a free
host port without changing the container network:

```bash
POSTGRES_PORT=55432 docker compose up --build
```

### Local development

Prerequisites: Python 3.11+, Node.js 22+, Docker Compose, and `make`.

```bash
cp .env.example .env
make install
make db
make migrate
```

Start the backend:

```bash
make backend
```

In another terminal, start the frontend:

```bash
make frontend
```

Open <http://127.0.0.1:3000>. The API is available at
<http://127.0.0.1:8000>, with interactive documentation at
<http://127.0.0.1:8000/docs>. Container-aware probes are exposed at
`/health/live` and `/health/ready`; readiness includes a database check.

If you only need the backend, the underlying command is:

```bash
.venv/bin/python -m uvicorn app.main:app \
  --app-dir backend \
  --env-file .env \
  --reload \
  --host 127.0.0.1 \
  --port 8000
```

### Optional synthetic fixtures

```bash
.venv/bin/python scripts/seed_dev_data.py
```

Seed rows are development fixtures, not real evidence. Do not use them in
screenshots, evaluations, reports, or deployments presented as real analysis.

## Configuration

The backend reads these environment variables:

| Variable | Default | Purpose |
| --- | --- | --- |
| `APP_ENV` | `development` | Runtime mode; use `staging` or `production` outside local development. |
| `DATABASE_URL` | Local PostgreSQL URL | SQLAlchemy database connection. |
| `REAL_INGESTION_ENABLED` | `false` | Allows connectors to persist collected source material. |
| `REAL_EXTRACTION_ENABLED` | Enabled in development/test | Allows extraction over collected material. |
| `REAL_ASK_ENABLED` | `true` | Enables grounded Ask/GraphRAG execution. |
| `EPHEMERAL_RUN_TTL_HOURS` | `24` | Deletes expired, unsaved run artifacts during backend startup; set `0` to disable. |
| `EPHEMERAL_CLEANUP_BATCH_SIZE` | `100` | Maximum expired runs cleaned during one startup. |
| `INGESTION_USER_AGENT` | Project identifier | Identity sent to public source APIs; operators should set an accurate value. |
| `INGESTION_ALLOWED_PORTS` | `80,443` | Outbound connector port allowlist. |
| `GITHUB_TOKEN` | Empty | Optional backend token for GitHub repository and issue search. |
| `SEMANTIC_SCHOLAR_API_KEY` | Empty | Optional Semantic Scholar API credential. |
| `REDDIT_CLIENT_ID` / `REDDIT_CLIENT_SECRET` | Empty | Required together to enable Reddit OAuth search. |
| `LLM_PROVIDER` | `heuristic` | Extraction provider: `heuristic`, `anthropic`, or `openai`. |
| `LLM_MODEL` | Provider default | Optional provider model override. |
| `LLM_REQUEST_TIMEOUT_SECONDS` | `45` | Per-request hosted LLM timeout, bounded to 5–300 seconds. |
| `LLM_MAX_RETRIES` | `1` | Hosted LLM retry count, bounded to 0–3. |
| `ANTHROPIC_API_KEY` | Empty | Credential used only when `LLM_PROVIDER=anthropic`. |
| `OPENAI_API_KEY` | Empty | Credential used only when `LLM_PROVIDER=openai`. |
| `CORS_ORIGINS` | Local frontend origins | Comma-separated explicit HTTP(S) origins; wildcards, credentials, and URL paths are rejected. |
| `BACKEND_API_URL` | `http://127.0.0.1:8000` | Server-only backend origin used by the Next.js `/api/*` rewrite. |
| `NEXT_PUBLIC_API_BASE_URL` | Empty | Optional absolute backend origin for the frontend; the local proxy is used when empty. |
| `NEXT_PUBLIC_SITE_URL` | `http://127.0.0.1:3000` | Public frontend origin used for absolute social metadata URLs. |

Keep real ingestion disabled until you have reviewed the source registry,
outbound-network policy, and the terms of every source being queried.

The default extraction path is local and heuristic. Optional Anthropic and
OpenAI provider integrations can be installed with:

```bash
.venv/bin/python -m pip install -e 'backend[llm]'
```

Set `LLM_PROVIDER` and the matching API key in the trusted backend runtime to
activate one. Never commit provider credentials or expose them through
`NEXT_PUBLIC_*` variables. In a split deployment, point `BACKEND_API_URL` at
the backend's private origin; set `NEXT_PUBLIC_API_BASE_URL` only when browsers
must call the backend directly.

### Real-time external search

Yes—when `REAL_INGESTION_ENABLED=true`, each new collection queries the
selected public providers at run time. This is live federated search, not a
general-purpose web crawler: coverage and freshness are limited by each
provider's public API or feed.

Before enabling it, edit the untracked `.env`:

```dotenv
REAL_INGESTION_ENABLED=true
INGESTION_USER_AGENT="THENEWS/0.1 (contact: you@example.org)"
```

Restart the backend after changing the environment. The interface disables
collection when the backend reports that real ingestion is off, and marks a
connector unavailable when required credentials are missing.

| Category | External provider | Notes |
| --- | --- | --- |
| News | Google News RSS | Aggregated reporting; it cannot confirm a fact by itself. |
| Encyclopedia | Wikipedia API | Background context, not primary evidence. |
| Tech forum | Hacker News via Algolia | Community signal only. |
| Academic | arXiv API | Primary paper records; requests are serialized and rate-limited. |
| Repositories | GitHub repository search | Optional token raises the public API allowance. |
| Engineering signals | GitHub Issues search | Issue discussion remains an unverified signal. |
| Academic index | Semantic Scholar with OpenAlex fallback | Index metadata is not treated as primary confirmation. |
| Models | Hugging Face Hub API | Primary model/repository activity within a limited scope. |
| Forum | Reddit OAuth API | Requires a Reddit application client ID and secret. |

The first-run selection combines News, Wikipedia, Hacker News, arXiv, and the
Semantic Scholar/OpenAlex academic index. This gives every default run a mix
of reporting, context, community signal, academic discovery, and a
primary-paper source. arXiv's legacy API is serialized and protected by an
eight-second request timeout so a slow provider cannot stall the whole
collection indefinitely.

Optional backend-only credentials:

| Variable | Used by |
| --- | --- |
| `GITHUB_TOKEN` | GitHub repository and issue search |
| `SEMANTIC_SCHOLAR_API_KEY` | Semantic Scholar; OpenAlex remains the public fallback |
| `REDDIT_CLIENT_ID` / `REDDIT_CLIENT_SECRET` | Reddit OAuth search |

The topic, optional focus text, and generated search variants are transmitted
to every selected provider. Do not submit confidential, personal, regulated,
or embargoed queries. Providers can log requests under their own privacy and
retention terms. Review their API terms and attribution requirements before
operating this software; Google News RSS in particular is an integration that
operators should validate for their intended use.

Outbound collection accepts only public HTTP(S) destinations on ports 80 and
443 by default, rejects private/loopback targets and unsafe redirects, ignores
ambient proxy variables, caps response bodies, and applies a total request
deadline. `INGESTION_ALLOWED_PORTS` can change the port allowlist, but expanding
it weakens the default egress boundary.

Collection records—including queries, source URLs, excerpts, and provider
metadata—are stored in PostgreSQL. Unsaved runs are marked `ephemeral`; their
run-level query, report, graph, and binding records expire on backend startup
after `EPHEMERAL_RUN_TTL_HOURS`. Shared source, claim, evidence, and event rows
are retained because a saved run may still reference them. This startup cleanup
is a safety net, not a continuous erasure guarantee: operators still need a
deployment-specific retention process, and closing the browser does not delete
collected data.

## Evidence and data safety

THENEWS is designed around a few non-negotiable boundaries:

- Every claim should retain source and evidence provenance.
- Confidence and popularity/signal are separate measures.
- Community discussion may reveal a signal but cannot confirm a fact by
  itself.
- Contradictions and evidence gaps remain visible.
- Development fixtures and real-ingestion records have distinct lineage.
- A missing source is uncertainty, not permission to fill a gap with model
  knowledge.

Operators remain responsible for source terms, robots policies, copyright,
privacy, retention, and applicable law. The MIT license covers this
repository's code; it does not grant rights to collected third-party content.
This project is not a substitute for professional legal, medical, financial,
or safety advice.

## Repository layout

```text
backend/   FastAPI application, data model, migrations, pipeline, and tests
frontend/  Next.js interface, API client, components, and tests
infra/     Local infrastructure configuration
scripts/   Source bootstrap, development seed, and smoke-test utilities
```

## Development

Run the same local quality gates used by CI:

```bash
make test
make audit
```

Against a running backend, the safe smoke test creates an isolated empty run,
checks the API lifecycle, then cancels it:

```bash
make smoke
```

Use `scripts/smoke_test_app.py --live` only when you intentionally want the
test to contact external providers and persist their returned metadata.

## Contributing

Contributions are welcome—from a new connector or graph traversal strategy to
accessibility, evaluation, documentation, and performance improvements.

Start with [CONTRIBUTING.md](CONTRIBUTING.md), follow the
[Code of Conduct](CODE_OF_CONDUCT.md), and keep pull requests focused. Changes
to analysis behavior should include tests and must preserve source/evidence
lineage. Please use [SECURITY.md](SECURITY.md) instead of a public issue for a
suspected vulnerability.

## Project status

THENEWS is an alpha research preview. The core local workflow—live collection,
observable analysis, saved reports, evidence graphs, and grounded Q&A—is
implemented and covered by automated checks. APIs and migrations may still
change before the first stable release.

High-value roadmap areas:

- durable workers and scheduled retention for long-running or shared
  deployments;
- authentication, authorization, tenant isolation, and operator-grade rate
  limits;
- richer graph retrieval evaluation and optional embedding/vector backends;
- export formats, connector plugins, and reproducible benchmark datasets; and
- deployment observability, backups, and privacy-policy tooling.

If one of those matches your interests, open a focused proposal before
starting a large change.

## Security

Please do not report vulnerabilities in a public issue. Use the process in
[SECURITY.md](SECURITY.md). The most important current limitation is that the
application assumes a trusted local operator and trusted network boundary.

## License

THENEWS is available under the [MIT License](LICENSE).
