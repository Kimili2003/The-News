"""Hacker News full-text search via Algolia — works for any query.

Endpoint: ``https://hn.algolia.com/api/v1/search?query=<q>&hitsPerPage=<n>``
No API key.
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
    search_url = f"https://hn.algolia.com/api/v1/search?query={quote_plus(query)}&hitsPerPage={limit}&tags=story"
    try:
        with opener(search_url, timeout=15) as response:
            data = json.loads(response.read())
    except Exception as exc:  # noqa: BLE001
        return ConnectorResult(
            items=[],
            skipped=True,
            message=f"hn_search failed: {type(exc).__name__}",
        )

    hits = data.get("hits") or []
    items: list[FetchedItem] = []
    for hit in hits[:limit]:
        title = hit.get("title") or hit.get("story_title") or "Untitled"
        link = hit.get("url") or f"https://news.ycombinator.com/item?id={hit.get('objectID')}"
        created_at = hit.get("created_at_i")
        published = datetime.fromtimestamp(float(created_at), tz=timezone.utc) if created_at else None
        items.append(
            FetchedItem(
                url=link,
                title=title[:300],
                snippet=(hit.get("story_text") or hit.get("comment_text") or "")[:480],
                author=hit.get("author"),
                published_at=published,
                metadata={
                    "discovery": "hackernews",
                    "points": hit.get("points"),
                    "num_comments": hit.get("num_comments"),
                    "permalink": f"https://news.ycombinator.com/item?id={hit.get('objectID')}",
                },
            )
        )
    return ConnectorResult(items=items)
