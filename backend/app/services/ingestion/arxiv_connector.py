import threading
import time
from datetime import datetime
from urllib.parse import quote_plus
from xml.etree import ElementTree

from app.services.ingestion.http import open_url
from app.services.ingestion.types import ConnectorResult, FetchedItem

ATOM = "{http://www.w3.org/2005/Atom}"
ARXIV_MIN_REQUEST_INTERVAL_SECONDS = 3.0
ARXIV_REQUEST_TIMEOUT_SECONDS = 8.0
_ARXIV_REQUEST_LOCK = threading.Lock()
_ARXIV_NEXT_START = 0.0


def _text(element: ElementTree.Element | None, name: str) -> str | None:
    if element is None:
        return None
    child = element.find(name)
    if child is not None and child.text:
        return " ".join(child.text.split())
    return None


def _date(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def _api_url(source_url: str, limit: int) -> str:
    if "export.arxiv.org/api/query" in source_url:
        return source_url
    query = quote_plus(source_url)
    return f"https://export.arxiv.org/api/query?search_query=all:{query}&start=0&max_results={limit}"


def _search_url(query: str, limit: int) -> str:
    return f"https://export.arxiv.org/api/query?search_query=all:{quote_plus(query)}&start=0&max_results={limit}"


def _read_rate_limited(opener, request_url: str, *, apply_limit: bool) -> bytes:
    global _ARXIV_NEXT_START
    if not apply_limit:
        with opener(
            request_url,
            timeout=ARXIV_REQUEST_TIMEOUT_SECONDS,
        ) as response:
            return response.read()
    # arXiv's legacy API requires one connection at a time and at least three
    # seconds between request starts across the application.
    with _ARXIV_REQUEST_LOCK:
        delay = _ARXIV_NEXT_START - time.monotonic()
        if delay > 0:
            time.sleep(delay)
        _ARXIV_NEXT_START = time.monotonic() + ARXIV_MIN_REQUEST_INTERVAL_SECONDS
        with opener(
            request_url,
            timeout=ARXIV_REQUEST_TIMEOUT_SECONDS,
        ) as response:
            return response.read()


def fetch(url: str, *, limit: int = 10, opener=None) -> ConnectorResult:
    custom_opener = opener is not None
    opener = opener or open_url
    body = _read_rate_limited(
        opener,
        _api_url(url, limit),
        apply_limit=not custom_opener,
    )
    return _parse(body, fallback_url=url, limit=limit)


def search(query: str, *, limit: int = 10, opener=None) -> ConnectorResult:
    """Search a plain topic while always targeting the fixed arXiv API host."""
    custom_opener = opener is not None
    opener = opener or open_url
    body = _read_rate_limited(
        opener,
        _search_url(query, limit),
        apply_limit=not custom_opener,
    )
    return _parse(body, fallback_url=query, limit=limit)


def _parse(body: bytes, *, fallback_url: str, limit: int) -> ConnectorResult:
    root = ElementTree.fromstring(body)
    items: list[FetchedItem] = []
    for entry in root.findall(f"{ATOM}entry")[:limit]:
        link_node = entry.find(f"{ATOM}id")
        summary = _text(entry, f"{ATOM}summary")
        authors = [_text(author, f"{ATOM}name") for author in entry.findall(f"{ATOM}author")]
        items.append(
            FetchedItem(
                url=(link_node.text.strip() if link_node is not None and link_node.text else fallback_url),
                title=_text(entry, f"{ATOM}title") or "Untitled arXiv item",
                text=summary,
                snippet=summary,
                author=", ".join(author for author in authors if author) or None,
                published_at=_date(_text(entry, f"{ATOM}published")),
                metadata={"connector": "arxiv"},
            )
        )
    return ConnectorResult(items=items)
