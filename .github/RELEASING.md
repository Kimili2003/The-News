# Releasing THENEWS

THENEWS uses semantic versioning for tagged source releases. Until `1.0.0`,
minor releases may contain documented API, schema, or configuration changes.
Releases do not imply production-readiness or long-term support.

## Release checklist

1. Choose the version from the user-visible change:
   - patch for backward-compatible fixes;
   - minor for backward-compatible features or an explicitly documented
     pre-1.0 breaking change;
   - major for breaking changes after 1.0.
2. Move relevant entries from `Unreleased` in `CHANGELOG.md` into a dated
   version section.
3. Keep the version in `backend/pyproject.toml`, `frontend/package.json`, and
   `CITATION.cff` aligned. Refresh `frontend/package-lock.json` when its package
   metadata changes.
4. Document migrations, new environment variables, source-policy changes,
   known limitations, and any manual upgrade steps.
5. Run all checks from `CONTRIBUTING.md` against a clean checkout and a fresh
   database. Confirm the GitHub Actions checks pass.
6. Review the diff and repository history for credentials, personal data,
   generated data, private queries, and third-party content.
7. Create an annotated `vX.Y.Z` tag from `main`, then publish GitHub release
   notes based on the changelog. Mark pre-1.0 builds as pre-releases when their
   stability warrants it.

The repository currently publishes source releases only. Do not claim that a
container image, PyPI package, npm package, migration path, or support period
exists unless it has been separately built, verified, and documented.
