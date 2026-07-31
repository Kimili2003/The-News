# Changelog

Notable changes to THENEWS are recorded here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and tagged releases
will follow [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## Unreleased

### Added

- A focused workspace for collecting, analyzing, and revisiting topic
  research.
- Live federated discovery across supported news, academic, encyclopedia,
  repository, model-hub, and community providers.
- Observable collection and analysis progress with reconnectable event
  streams and explicit partial-result diagnostics.
- Evidence-first RAG and GraphRAG retrieval with citations, contradictions,
  uncertainty, and insufficient-evidence outcomes.
- Open-source governance, contribution guidance, automated CI, CodeQL
  analysis, dependency review, and dependency update configuration.

### Changed

- The interface centers the primary analysis, collection, history, and
  architecture workflows.
- Collection uses bounded parallel queries, per-provider policy limits, and
  run-scoped provenance metadata.

### Security

- External requests reject unsafe destinations and redirects, enforce request
  deadlines and response-size limits, and avoid ambient proxy settings.
- Configuration defaults to local-only operation with real ingestion disabled.
- Logs and user-visible diagnostics redact credentials and sensitive URL
  components.

This project has not published a tagged release yet.
