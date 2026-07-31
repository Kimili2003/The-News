# Security Policy

## Project status

THENEWS is currently a research preview intended for a trusted local operator.
There is no production release with long-term security support yet. Security
fixes are applied to the latest code on `main`.

The current application does not provide authentication, authorization,
multi-tenant isolation, or production-grade rate limiting. Do not bind it to a
public interface or place it on an untrusted network without adding those
controls.

## Report a vulnerability

Please report suspected vulnerabilities privately through this repository's
GitHub **Security** tab using **Report a vulnerability**. Do not include
exploit details, credentials, personal data, or an unpatched vulnerability in
a public issue or discussion.

Include, when possible:

- the affected component and version or commit;
- a minimal reproduction using synthetic data;
- the expected and observed behavior;
- the potential impact; and
- any mitigation you have already tested.

Maintainers will acknowledge reports and coordinate remediation on a
best-effort basis. This community project does not currently offer a response
time or bug-bounty guarantee.

## Safe local operation

- Keep the API bound to `127.0.0.1` unless a trusted reverse proxy enforces
  authentication, authorization, TLS, request limits, and rate limits.
- Keep `REAL_INGESTION_ENABLED=false` until source URLs and outbound access
  have been reviewed.
- Treat source URLs, source content, uploaded data, and model output as
  untrusted input.
- Store secrets outside the repository, browser storage, logs, and database.
- Use distinct non-default database credentials outside local development.
- Revoke and rotate a credential immediately if it may have been exposed.
- Do not use real personal, confidential, or regulated data in development
  fixtures or vulnerability reports.

## Dependency and data considerations

Before deployment, review Python, npm, container, LLM-provider, and source
connector dependencies for known vulnerabilities. Operators are responsible
for source licensing, privacy, retention, deletion, and the security of any
collected content.
