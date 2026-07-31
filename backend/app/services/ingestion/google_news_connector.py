"""Google News RSS connector — universal news coverage for any query.

Uses the public ``news.google.com/rss/search`` endpoint. No API key. The
endpoint accepts any query and returns up to 100 articles from a mix of
publishers.

Example URL::

    https://news.google.com/rss/search?q=NVIDIA&hl=en-US&gl=US&ceid=US:en

The ``url`` argument to ``fetch`` is always treated as an untrusted plain query
string. The connector itself owns the fixed Google News endpoint.
"""

from __future__ import annotations

from datetime import datetime
from email.utils import parsedate_to_datetime
from html import unescape as html_unescape
from urllib.parse import quote_plus
from xml.etree import ElementTree

from app.services.ingestion.http import open_url
from app.services.ingestion.types import ConnectorResult, FetchedItem


def _build_url(query: str, *, hl: str = "en-US", gl: str = "US", ceid: str = "US:en") -> str:
    return f"https://news.google.com/rss/search?q={quote_plus(query)}&hl={hl}&gl={gl}&ceid={ceid}"


def _text(element: ElementTree.Element | None, name: str) -> str | None:
    if element is None:
        return None
    child = element.find(name)
    if child is not None and child.text:
        return child.text.strip()
    return None


def _date(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return parsedate_to_datetime(value)
    except (TypeError, ValueError):
        return None


def fetch(url: str, *, limit: int = 25, opener=None) -> ConnectorResult:
    opener = opener or open_url
    feed_url = _build_url(url)
    try:
        with opener(feed_url, timeout=20) as response:
            body = response.read()
    except Exception as exc:  # noqa: BLE001
        return ConnectorResult(
            items=[],
            skipped=True,
            message=f"google_news fetch failed: {type(exc).__name__}",
        )

    try:
        root = ElementTree.fromstring(body)
    except ElementTree.ParseError as exc:
        return ConnectorResult(
            items=[],
            skipped=True,
            message=f"google_news parse failed: {type(exc).__name__}",
        )

    items: list[FetchedItem] = []
    for node in root.findall("./channel/item")[:limit]:
        title = _text(node, "title") or "Untitled"
        link = _text(node, "link") or feed_url
        description = _text(node, "description") or ""
        source_text = _text(node, "source") or ""
        published = _date(_text(node, "pubDate"))
        # Strip HTML tags from the description (Google embeds an <a> wrapper)
        snippet = _strip_html(description)[:480]
        items.append(
            FetchedItem(
                url=link,
                title=title[:300],
                snippet=snippet,
                published_at=published,
                metadata={"publisher": source_text, "discovery": "google_news"},
            )
        )
    return ConnectorResult(items=items)


def _strip_html(html: str) -> str:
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
    return html_unescape("".join(out)).strip()
