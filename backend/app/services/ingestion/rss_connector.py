from datetime import datetime
from email.utils import parsedate_to_datetime
from urllib.request import urlopen
from xml.etree import ElementTree

from app.services.ingestion.http import open_url
from app.services.ingestion.types import ConnectorResult, FetchedItem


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
        try:
            return datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None


def fetch(url: str, *, limit: int = 10, opener=None) -> ConnectorResult:
    opener = opener or open_url
    with opener(url, timeout=20) as response:
        body = response.read()
    root = ElementTree.fromstring(body)
    items: list[FetchedItem] = []

    for node in root.findall("./channel/item")[:limit]:
        title = _text(node, "title") or "Untitled RSS item"
        link = _text(node, "link") or url
        description = _text(node, "description")
        items.append(
            FetchedItem(
                url=link,
                title=title,
                text=description,
                snippet=description,
                author=_text(node, "author"),
                published_at=_date(_text(node, "pubDate")),
                metadata={"connector": "rss"},
            )
        )

    if not items:
        for node in root.findall("{http://www.w3.org/2005/Atom}entry")[:limit]:
            title = _text(node, "{http://www.w3.org/2005/Atom}title") or "Untitled Atom item"
            link_node = node.find("{http://www.w3.org/2005/Atom}link")
            link = link_node.attrib.get("href") if link_node is not None else url
            summary = _text(node, "{http://www.w3.org/2005/Atom}summary") or _text(node, "{http://www.w3.org/2005/Atom}content")
            items.append(
                FetchedItem(
                    url=link or url,
                    title=title,
                    text=summary,
                    snippet=summary,
                    author=_text(node, "{http://www.w3.org/2005/Atom}author"),
                    published_at=_date(_text(node, "{http://www.w3.org/2005/Atom}updated")),
                    metadata={"connector": "rss"},
                )
            )

    return ConnectorResult(items=items)
