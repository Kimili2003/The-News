"""Wikipedia connector — encyclopedia coverage for any query.

Uses Wikipedia's free generator search API and requests plain-text lead
extracts in the same call. Auto-detects the most appropriate language wiki
based on input characters (Chinese → zh.wikipedia, otherwise English).

No API key required.
"""

from __future__ import annotations

import json
from urllib.parse import quote_plus, urlencode

from app.services.ingestion.http import ingestion_user_agent, open_url
from app.services.ingestion.types import ConnectorResult, FetchedItem


def _wiki_lang(query: str) -> str:
    """Pick the wiki language based on the script."""
    for ch in query:
        # CJK Unified Ideographs
        if "一" <= ch <= "鿿":
            return "zh"
        # Arabic
        if "؀" <= ch <= "ۿ":
            return "ar"
        # Cyrillic
        if "Ѐ" <= ch <= "ӿ":
            return "ru"
    return "en"


def _search_url(query: str, lang: str, limit: int) -> str:
    params = urlencode(
        {
            "action": "query",
            "generator": "search",
            "gsrsearch": query,
            "gsrnamespace": "0",
            "gsrlimit": str(limit),
            "prop": "extracts|info",
            "exintro": "1",
            "explaintext": "1",
            "exsentences": "3",
            "inprop": "url",
            "format": "json",
            "formatversion": "2",
        }
    )
    return f"https://{lang}.wikipedia.org/w/api.php?{params}"


def fetch(url: str, *, limit: int = 10, opener=None) -> ConnectorResult:
    """Search Wikipedia for the given query.

    ``url`` is treated as the query string.
    """
    opener = opener or open_url
    query = url
    lang = _wiki_lang(query)
    search = _search_url(query, lang, limit)
    headers = {
        "User-Agent": ingestion_user_agent(),
        "Accept": "application/json",
    }
    try:
        with opener(search, timeout=15, headers=headers) as response:
            data = json.loads(response.read())
    except Exception as exc:  # noqa: BLE001
        return ConnectorResult(
            items=[],
            skipped=True,
            message=f"wikipedia search failed: {type(exc).__name__}",
        )

    pages = (data.get("query") or {}).get("pages") or []
    pages = sorted(
        (page for page in pages if isinstance(page, dict)),
        key=lambda page: page.get("index", limit + 1),
    )
    items: list[FetchedItem] = []
    for page in pages[:limit]:
        title = page.get("title") or "Untitled"
        page_url = page.get("fullurl") or f"https://{lang}.wikipedia.org/wiki/{quote_plus(title.replace(' ', '_'))}"
        snippet = " ".join(str(page.get("extract") or "").split())
        items.append(
            FetchedItem(
                url=page_url,
                title=title[:300],
                snippet=snippet[:480],
                metadata={
                    "discovery": "wikipedia",
                    "lang": lang,
                    "pageId": page.get("pageid"),
                },
            )
        )
    return ConnectorResult(items=items)
