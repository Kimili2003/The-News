# Contributing to THENEWS

Thank you for helping make research synthesis more transparent and
evidence-aware. Contributions of focused fixes, tests, documentation, design
improvements, and carefully scoped source connectors are welcome.

By participating, you agree to follow `CODE_OF_CONDUCT.md`. Report
vulnerabilities privately through the process in `SECURITY.md`, never through
a public issue.

## Before you start

- Search existing issues before filing a new one.
- Use the issue forms for reproducible bugs and substantial feature proposals.
- Discuss broad architecture, data-model, privacy, or source-policy changes
  before investing in a large implementation.
- Keep pull requests narrow enough to review and revert independently.

## Development setup

Follow the prerequisites and quick start in `README.md`. Do not use production
credentials or confidential queries in development.

Run backend checks from the repository root:

```bash
make lint
cd backend
../.venv/bin/python -m pytest -q
```

Run frontend checks:

```bash
cd frontend
npm test
npm run typecheck
npm run build
```

When a database migration changes, also test it against a fresh PostgreSQL
database:

```bash
cd backend
../.venv/bin/python -m alembic upgrade head
../.venv/bin/python -m alembic check
```

Real provider calls should not be required for the test suite. Mock network
boundaries with realistic sanitized fixtures and cover timeout, malformed
response, empty-result, and rate-limit behavior.

## Engineering expectations

- Add or update tests for behavioral changes.
- Preserve raw-source, claim, evidence, citation, and graph lineage.
- Keep confidence separate from popularity, and evidence separate from
  reporting, opinion, inference, prediction, and community signal.
- Treat external content and model output as untrusted.
- Bound outbound request time, body size, redirects, concurrency, and retries.
- Never expose backend credentials to the browser or a `NEXT_PUBLIC_*`
  variable.
- Include reversible Alembic migrations for schema changes and explain
  compatibility or data-migration consequences.
- Keep UI states understandable for loading, partial success, no results,
  cancellation, failure, and reconnecting progress streams.
- Avoid committing caches, virtual environments, build output, database dumps,
  generated research data, or copied third-party content.

Substantial AI-assisted contributions are welcome, but the contributor remains
responsible for correctness, licensing, tests, security, and understanding
every submitted line. Remove prompt content, private context, and generated
attribution claims from the patch.

## Pull requests

A useful pull request contains:

- a concise explanation of the problem and chosen approach;
- a linked issue when one exists;
- exact validation commands and results;
- sanitized screenshots for visual changes;
- migration and rollback notes when data or schemas change;
- configuration, privacy, and source-policy documentation when applicable;
- an `Unreleased` changelog entry for user-visible behavior.

All automated checks must pass. Reviewers may request a smaller scope,
additional evidence, or safety changes. Approval is based on project fit and
maintainability; submitting a contribution does not guarantee inclusion.

## Licensing

By submitting a contribution, you agree that it may be distributed under the
repository's MIT License. Only submit work you have the right to license.
Third-party source content, datasets, screenshots, and model output may have
different terms and should not be added unless redistribution is clearly
permitted and necessary.
