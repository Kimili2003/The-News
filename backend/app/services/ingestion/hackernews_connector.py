import json
from datetime import datetime, timezone
from urllib.request import urlopen

from app.services.ingestion.http import open_url
from app.services.ingestion.types import ConnectorResult, FetchedItem


def _item_url(item_id: int) -> str:
    return f"https://hacker-news.firebaseio.com/v0/item/{item_id}.json"


def fetch(url: str, *, limit: int = 10, opener=None) -> ConnectorResult:
    opener = opener or open_url
    with opener(url, timeout=20) as response:
        payload = json.loads(response.read().decode("utf-8"))

    if isinstance(payload, list):
        ids = payload[:limit]
        items: list[FetchedItem] = []
        for item_id in ids:
            with opener(_item_url(int(item_id)), timeout=20) as item_response:
                item = json.loads(item_response.read().decode("utf-8"))
            items.append(_to_fetched_item(item))
        return ConnectorResult(items=items)

    return ConnectorResult(items=[_to_fetched_item(payload)])


def _to_fetched_item(item: dict) -> FetchedItem:
    item_id = item.get("id")
    hn_url = f"https://news.ycombinator.com/item?id={item_id}" if item_id is not None else "https://news.ycombinator.com"
    title = item.get("title") or item.get("text") or "Hacker News item"
    text = item.get("text")
    return FetchedItem(
        url=item.get("url") or hn_url,
        title=title,
        text=text,
        snippet=text,
        author=item.get("by"),
        published_at=datetime.fromtimestamp(item["time"], tz=timezone.utc) if item.get("time") else None,
        metadata={"connector": "hackernews", "hackerNewsId": item_id, "discussionUrl": hn_url},
    )
