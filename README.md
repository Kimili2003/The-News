# Evidence-Backed Intelligence System

## Product Summary

This repository is the foundation for an evidence-backed intelligence system for AI, robotics, and tech policy. The system is not a normal news aggregator and not a generic AI news summarizer. Its core job is to extract important claims from multiple source types and link those claims to evidence, source metadata, contradiction status, confidence, signal strength, and uncertainty.

The product must clearly separate verified facts, reported claims, community signals, opinions, disputed claims, inferences, and predictions.

## Current Development Phase

Current phase: Step 1, architecture contract and repository foundation.

No production frontend, backend, ingestion pipeline, scoring engine, Ask AI system, or GraphRAG implementation exists yet. GraphRAG is future-phase only and must wait until reliable Event / Claim / Evidence / Source / Entity data exists.

## Repository Structure

```text
frontend/  Future user interface and frontend tests.
backend/   Future API, data model, services, pipeline jobs, and backend tests.
docs/      Source-of-truth architecture, data, API, pipeline, QA, and agent contracts.
infra/     Future local and deployment infrastructure.
scripts/   Future developer, seed, pipeline, and evaluation scripts.
```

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

Agents should work only inside their assigned directories and must update contracts, implementation, and tests together when changing shared behavior.

## Source of Truth Warning

The documents in `docs/` are the source of truth for this project. Do not implement features that contradict them. Do not present mock data, placeholder logic, or speculative outputs as production evidence-backed intelligence.

