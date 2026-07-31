"""OpenAlex work search used as a public academic-index fallback."""

from __future__ import annotations

import json
from datetime import datetime
from urllib.parse import urlencode

from app.services.ingestion.http import ingestion_user_agent, open_url
from app.services.ingestion.types import ConnectorResult, FetchedItem


def _parse_date(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return None


def _abstract(inverted_index: dict | None) -> str:
    if not inverted_index:
        return ""
    positioned: list[tuple[int, str]] = []
    for word, positions in inverted_index.items():
        for position in positions or []:
            if isinstance(position, int):
                positioned.append((position, word))
    positioned.sort()
    return " ".join(word for _, word in positioned)


def fetch(query: str, *, limit: int = 10, opener=None) -> ConnectorResult:
    opener = opener or open_url
    params = urlencode(
        {
            "search": query,
            "per-page": str(min(max(limit, 1), 20)),
        }
    )
    api_url = f"https://api.openalex.org/works?{params}"
    headers = {
        "Accept": "application/json",
        "User-Agent": ingestion_user_agent(),
    }
    try:
        with opener(api_url, timeout=15, headers=headers) as response:
            payload = json.loads(response.read())
    except Exception as exc:  # noqa: BLE001 - one source must not fail a run.
        return ConnectorResult(
            items=[],
            skipped=True,
            message=f"openalex search failed: {type(exc).__name__}",
        )

    items: list[FetchedItem] = []
    for work in (payload.get("results") or [])[:limit]:
        title = work.get("display_name") or work.get("title")
        primary_location = work.get("primary_location") or {}
        landing_page = primary_location.get("landing_page_url")
        work_url = work.get("doi") or landing_page or work.get("id")
        if not title or not work_url:
            continue
        authors = [(authorship.get("author") or {}).get("display_name") for authorship in (work.get("authorships") or [])]
        authors = [author for author in authors if author]
        abstract = _abstract(work.get("abstract_inverted_index"))
        source = primary_location.get("source") or {}
        items.append(
            FetchedItem(
                url=work_url,
                title=title[:300],
                snippet=abstract[:480],
                author=", ".join(authors[:3]) or None,
                published_at=_parse_date(work.get("publication_date")),
                metadata={
                    "discovery": "openalex",
                    "openAlexId": work.get("id"),
                    "type": work.get("type"),
                    "year": work.get("publication_year"),
                    "venue": source.get("display_name"),
                    "citedByCount": work.get("cited_by_count"),
                },
            )
        )
    return ConnectorResult(items=items)
