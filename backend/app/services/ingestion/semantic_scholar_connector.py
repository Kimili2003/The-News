"""Semantic Scholar paper search — broader academic coverage than arXiv alone.

Endpoint::

    https://api.semanticscholar.org/graph/v1/paper/search?query=<q>&limit=<n>&fields=title,abstract,year,authors,venue,url,externalIds

No API key required for low-volume usage. Polite ``User-Agent`` recommended.
"""

from __future__ import annotations

import json
import os
import threading
import time
from datetime import datetime
from urllib.error import HTTPError
from urllib.parse import quote_plus

from app.services.ingestion import openalex_connector
from app.services.ingestion.http import ingestion_user_agent, open_url
from app.services.ingestion.types import ConnectorResult, FetchedItem

_COOLDOWN_LOCK = threading.Lock()
_COOLDOWN_UNTIL = 0.0
_DEFAULT_RATE_LIMIT_COOLDOWN_SECONDS = 120
_MAX_RATE_LIMIT_COOLDOWN_SECONDS = 600


def _cooldown_remaining() -> float:
    with _COOLDOWN_LOCK:
        return max(0.0, _COOLDOWN_UNTIL - time.monotonic())


def _start_rate_limit_cooldown(error: HTTPError) -> None:
    global _COOLDOWN_UNTIL
    retry_after = error.headers.get("Retry-After") if error.headers else None
    try:
        seconds = int(retry_after) if retry_after else _DEFAULT_RATE_LIMIT_COOLDOWN_SECONDS
    except ValueError:
        seconds = _DEFAULT_RATE_LIMIT_COOLDOWN_SECONDS
    seconds = max(30, min(seconds, _MAX_RATE_LIMIT_COOLDOWN_SECONDS))
    with _COOLDOWN_LOCK:
        _COOLDOWN_UNTIL = max(_COOLDOWN_UNTIL, time.monotonic() + seconds)


def _reset_cooldown_for_tests() -> None:
    global _COOLDOWN_UNTIL
    with _COOLDOWN_LOCK:
        _COOLDOWN_UNTIL = 0.0


def _openalex_fallback(
    query: str,
    *,
    limit: int,
    opener,
    reason: str,
) -> ConnectorResult:
    fallback = openalex_connector.fetch(query, limit=limit, opener=opener)
    if fallback.items:
        return ConnectorResult(
            items=fallback.items,
            message=f"Semantic Scholar was unavailable; OpenAlex fallback was used ({reason}).",
        )
    return ConnectorResult(
        items=[],
        skipped=True,
        message=(f"Semantic Scholar was unavailable ({reason}); {fallback.message or 'OpenAlex fallback returned no items'}"),
    )


def fetch(url: str, *, limit: int = 10, opener=None) -> ConnectorResult:
    opener = opener or open_url
    query = url
    if _cooldown_remaining() > 0:
        return _openalex_fallback(
            query,
            limit=limit,
            opener=opener,
            reason="rate-limit cooldown active",
        )
    api_url = (
        "https://api.semanticscholar.org/graph/v1/paper/search"
        f"?query={quote_plus(query)}&limit={min(limit, 20)}"
        "&fields=title,abstract,year,authors,venue,url,externalIds"
    )
    headers = {
        "User-Agent": ingestion_user_agent(),
        "Accept": "application/json",
    }
    api_key = os.getenv("SEMANTIC_SCHOLAR_API_KEY", "").strip()
    if api_key:
        headers["x-api-key"] = api_key
    try:
        with opener(api_url, timeout=15, headers=headers) as response:
            data = json.loads(response.read())
    except HTTPError as exc:
        if exc.code == 429:
            _start_rate_limit_cooldown(exc)
        return _openalex_fallback(
            query,
            limit=limit,
            opener=opener,
            reason=f"HTTP {exc.code}",
        )
    except Exception as exc:  # noqa: BLE001
        return _openalex_fallback(
            query,
            limit=limit,
            opener=opener,
            reason=type(exc).__name__,
        )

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
