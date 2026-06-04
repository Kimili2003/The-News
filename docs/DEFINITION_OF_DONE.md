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

