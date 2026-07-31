"""GitHub Issues search — community + engineering signal for any topic.

Endpoint (unauthenticated, 10 reqs/min)::

    https://api.github.com/search/issues?q=<query>+in:title,body&sort=updated&per_page=<n>

Captures both open and closed issues across all public repos.
"""

from __future__ import annotations

import json
import os
from datetime import datetime
from urllib.parse import urlencode

from app.services.ingestion.http import ingestion_user_agent, open_url
from app.services.ingestion.types import ConnectorResult, FetchedItem


def fetch(url: str, *, limit: int = 10, opener=None) -> ConnectorResult:
    opener = opener or open_url
    query = url
    api_url = "https://api.github.com/search/issues?" + urlencode(
        {
            "q": f"{query} in:title,body is:issue",
            "sort": "updated",
            "per_page": str(min(max(limit, 1), 20)),
        }
    )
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
            data = json.loads(response.read())
    except Exception as exc:  # noqa: BLE001
        return ConnectorResult(
            items=[],
            skipped=True,
            message=f"github_issues failed: {type(exc).__name__}",
        )

    issues = data.get("items") or []
    items: list[FetchedItem] = []
    for issue in issues[:limit]:
        title = issue.get("title") or "Untitled issue"
        link = issue.get("html_url") or "https://github.com"
        body = (issue.get("body") or "")[:480]
        state = issue.get("state")
        comments = issue.get("comments", 0)
        snippet = f"[{state}, {comments} comment(s)] {body}".strip()
        published = _parse_dt(issue.get("created_at"))
        user = issue.get("user") or {}
        repo_path = (issue.get("repository_url") or "").replace("https://api.github.com/repos/", "")
        items.append(
            FetchedItem(
                url=link,
                title=title[:300],
                snippet=snippet[:480],
                author=user.get("login"),
                published_at=published,
                metadata={
                    "discovery": "github_issues",
                    "repository": repo_path,
                    "state": state,
                    "comments": comments,
                    "labels": [label.get("name") for label in (issue.get("labels") or []) if label.get("name")],
                },
            )
        )
    return ConnectorResult(items=items)


def _parse_dt(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
