"""Semantic Scholar paper search — broader academic coverage than arXiv alone.

Endpoint::

    https://api.semanticscholar.org/graph/v1/paper/search?query=<q>&limit=<n>&fields=title,abstract,year,authors,venue,url,externalIds

No API key required for low-volume usage. Polite ``User-Agent`` recommended.
"""
from __future__ import annotations

import json
from datetime import datetime
from urllib.parse import quote_plus

from app.services.ingestion.http import open_url
from app.services.ingestion.types import ConnectorResult, FetchedItem


def fetch(url: str, *, limit: int = 10, opener=None) -> ConnectorResult:
    opener = opener or open_url
    query = url
    api_url = (
        "https://api.semanticscholar.org/graph/v1/paper/search"
        f"?query={quote_plus(query)}&limit={min(limit, 20)}"
        "&fields=title,abstract,year,authors,venue,url,externalIds"
    )
    headers = {
        "User-Agent": "evidence-intel/0.1 (research; contact@example.com)",
        "Accept": "application/json",
    }
    try:
        with opener(api_url, timeout=15, headers=headers) as response:
            data = json.loads(response.read())
    except Exception as exc:  # noqa: BLE001
        return ConnectorResult(items=[], skipped=True, message=f"semantic_scholar failed: {exc}")

    papers = data.get("data") or []
    items: list[FetchedItem] = []
    for p in papers[:limit]:
        title = p.get("title") or "Untitled paper"
        url_ = p.get("url") or _doi_link(p.get("externalIds") or {}) or "https://www.semanticscholar.org"
        abstract = (p.get("abstract") or "")[:480]
        year = p.get("year")
        published = datetime(int(year), 1, 1) if isinstance(year, int) else None
        authors = [a.get("name") for a in (p.get("authors") or []) if a.get("name")]
        items.append(
            FetchedItem(
                url=url_,
                title=title[:300],
                snippet=abstract,
                author=", ".join(authors[:3]) if authors else None,
                published_at=published,
                metadata={
                    "discovery": "semantic_scholar",
                    "venue": p.get("venue"),
                    "year": year,
                },
            )
        )
    return ConnectorResult(items=items)


def _doi_link(external_ids: dict) -> str | None:
    doi = external_ids.get("DOI")
    return f"https://doi.org/{doi}" if doi else None
