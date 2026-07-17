from datetime import datetime
from urllib.parse import quote_plus
from urllib.request import urlopen
from xml.etree import ElementTree

from app.services.ingestion.http import open_url
from app.services.ingestion.types import ConnectorResult, FetchedItem

ATOM = "{http://www.w3.org/2005/Atom}"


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


def fetch(url: str, *, limit: int = 10, opener=None) -> ConnectorResult:
    opener = opener or open_url
    with opener(_api_url(url, limit), timeout=20) as response:
        body = response.read()
    root = ElementTree.fromstring(body)
    items: list[FetchedItem] = []
    for entry in root.findall(f"{ATOM}entry")[:limit]:
        link_node = entry.find(f"{ATOM}id")
        summary = _text(entry, f"{ATOM}summary")
        authors = [_text(author, f"{ATOM}name") for author in entry.findall(f"{ATOM}author")]
        items.append(
            FetchedItem(
                url=(link_node.text.strip() if link_node is not None and link_node.text else url),
                title=_text(entry, f"{ATOM}title") or "Untitled arXiv item",
                text=summary,
                snippet=summary,
                author=", ".join(author for author in authors if author) or None,
                published_at=_date(_text(entry, f"{ATOM}published")),
                metadata={"connector": "arxiv"},
            )
        )
    return ConnectorResult(items=items)
