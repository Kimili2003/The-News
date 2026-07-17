"""Wikipedia connector — encyclopedia coverage for any query.

Uses Wikipedia's free search + REST summary endpoints. Auto-detects the most
appropriate language wiki based on input characters (Chinese → zh.wikipedia,
otherwise English).

No API key required.
"""
from __future__ import annotations

import json
from urllib.parse import quote_plus, urlencode

from app.services.ingestion.http import open_url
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
            "list": "search",
            "srsearch": query,
            "format": "json",
            "srlimit": str(limit),
            "srprop": "snippet|titlesnippet|wordcount|timestamp",
        }
    )
    return f"https://{lang}.wikipedia.org/w/api.php?{params}"


def _summary_url(title: str, lang: str) -> str:
    return f"https://{lang}.wikipedia.org/api/rest_v1/page/summary/{quote_plus(title)}"


def _strip_wiki_html(html: str) -> str:
    out: list[str] = []
    in_tag = False
    for ch in html:
        if ch == "<":
            in_tag = True
            continue
        if ch == ">":
            in_tag = False
            continue
        if not in_tag:
            out.append(ch)
    return "".join(out).strip()


def fetch(url: str, *, limit: int = 10, opener=None) -> ConnectorResult:
    """Search Wikipedia for the given query.

    ``url`` is treated as the query string.
    """
    opener = opener or open_url
    query = url
    lang = _wiki_lang(query)
    search = _search_url(query, lang, limit)
    headers = {
        "User-Agent": "evidence-intel/0.1 (https://github.com/research; contact@example.com)",
        "Accept": "application/json",
    }
    try:
        with opener(search, timeout=15, headers=headers) as response:
            data = json.loads(response.read())
    except Exception as exc:  # noqa: BLE001
        return ConnectorResult(items=[], skipped=True, message=f"wikipedia search failed: {exc}")

    hits = (data.get("query") or {}).get("search") or []
    items: list[FetchedItem] = []
    for hit in hits[:limit]:
        title = hit.get("title") or "Untitled"
        page_url = f"https://{lang}.wikipedia.org/wiki/{quote_plus(title.replace(' ', '_'))}"
        snippet = _strip_wiki_html(hit.get("snippet") or "")
        items.append(
            FetchedItem(
                url=page_url,
                title=title[:300],
                snippet=snippet[:480],
                metadata={"discovery": "wikipedia", "lang": lang, "wordcount": hit.get("wordcount")},
            )
        )
    return ConnectorResult(items=items)
