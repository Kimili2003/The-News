"""GitHub repository search for topic-driven discovery.

The releases connector expects a concrete ``github.com/owner/repository`` URL
and cannot search from a plain topic. This connector uses GitHub's public
repository-search API instead, with an optional backend-only token for higher
rate limits.
"""

from __future__ import annotations

import json
import os
from datetime import datetime
from urllib.parse import urlencode

from app.services.ingestion.http import ingestion_user_agent, open_url
from app.services.ingestion.types import ConnectorResult, FetchedItem


def _parse_date(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def fetch(query: str, *, limit: int = 10, opener=None) -> ConnectorResult:
    opener = opener or open_url
    params = urlencode(
        {
            "q": query,
            "sort": "updated",
            "order": "desc",
            "per_page": str(min(max(limit, 1), 20)),
        }
    )
    api_url = f"https://api.github.com/search/repositories?{params}"
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": ingestion_user_agent(),
        "X-GitHub-Api-Version": "2022-11-28",
    }
    token = os.getenv("GITHUB_TOKEN", "").strip()
    if token:
        headers["Authorization"] = f"Bearer {token}"

    try:
        with opener(api_url, timeout=15, headers=headers) as response:
            payload = json.loads(response.read())
    except Exception as exc:  # noqa: BLE001 - one source must not fail a run.
        return ConnectorResult(
            items=[],
            skipped=True,
            message=(f"github repository search failed: {type(exc).__name__}"),
        )

    items: list[FetchedItem] = []
    for repository in (payload.get("items") or [])[:limit]:
        full_name = repository.get("full_name") or repository.get("name")
        html_url = repository.get("html_url")
        if not full_name or not html_url:
            continue
        description = (repository.get("description") or "").strip()
        details = [
            value
            for value in (
                repository.get("language"),
                f"{repository.get('stargazers_count', 0):,} stars",
                (
                    f"license: {(repository.get('license') or {}).get('spdx_id')}"
                    if (repository.get("license") or {}).get("spdx_id")
                    else None
                ),
            )
            if value
        ]
        snippet = description
        if details:
            snippet = f"{description} · {' · '.join(details)}" if description else " · ".join(details)
        owner = repository.get("owner") or {}
        items.append(
            FetchedItem(
                url=html_url,
                title=full_name[:300],
                snippet=snippet[:480],
                author=owner.get("login"),
                published_at=_parse_date(repository.get("created_at")),
                metadata={
                    "discovery": "github_repositories",
                    "language": repository.get("language"),
                    "stars": repository.get("stargazers_count"),
                    "forks": repository.get("forks_count"),
                    "updatedAt": repository.get("updated_at"),
                    "archived": bool(repository.get("archived")),
                },
            )
        )
    return ConnectorResult(items=items)
