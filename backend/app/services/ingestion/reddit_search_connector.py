"""Reddit search connector — community / forum coverage for any query.

Uses Reddit's free public JSON endpoint::

    https://www.reddit.com/search.json?q=<query>&limit=25

No API key required. Reddit applies a UA-based rate limit; we send a polite
``User-Agent``.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from urllib.parse import quote_plus

from app.services.ingestion.http import open_url
from app.services.ingestion.types import ConnectorResult, FetchedItem


def fetch(url: str, *, limit: int = 25, opener=None) -> ConnectorResult:
    opener = opener or open_url
    query = url
    # old.reddit.com tends to be more permissive than the main www subdomain
    # for unauthenticated requests.
    search_url = (
        "https://old.reddit.com/search.json"
        f"?q={quote_plus(query)}&limit={limit}&sort=relevance&t=year"
    )
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (compatible; evidence-intel/0.1; +https://github.com/research)"
        ),
        "Accept": "application/json",
    }
    try:
        with opener(search_url, timeout=15, headers=headers) as response:
            data = json.loads(response.read())
    except Exception as exc:  # noqa: BLE001
        return ConnectorResult(items=[], skipped=True, message=f"reddit search failed: {exc}")

    children = (data.get("data") or {}).get("children") or []
    items: list[FetchedItem] = []
    for child in children[:limit]:
        post = child.get("data") or {}
        title = post.get("title") or "Untitled"
        # External link if present, else permalink to the discussion
        link = post.get("url_overridden_by_dest") or f"https://reddit.com{post.get('permalink', '')}"
        snippet = (post.get("selftext") or "")[:480]
        created_utc = post.get("created_utc")
        published = (
            datetime.fromtimestamp(float(created_utc), tz=timezone.utc) if created_utc else None
        )
        items.append(
            FetchedItem(
                url=link,
                title=title[:300],
                snippet=snippet,
                author=post.get("author"),
                published_at=published,
                metadata={
                    "discovery": "reddit",
                    "subreddit": post.get("subreddit"),
                    "score": post.get("score"),
                    "num_comments": post.get("num_comments"),
                    "permalink": f"https://reddit.com{post.get('permalink', '')}",
                },
            )
        )
    return ConnectorResult(items=items)
