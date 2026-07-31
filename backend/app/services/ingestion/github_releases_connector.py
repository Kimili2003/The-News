import json
from datetime import datetime
from urllib.request import Request

from app.services.ingestion.http import ingestion_user_agent, open_url
from app.services.ingestion.types import ConnectorResult, FetchedItem


def _parse_date(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def _api_url(source_url: str) -> str:
    marker = "github.com/"
    if marker not in source_url:
        return source_url
    owner_repo = source_url.split(marker, 1)[1].strip("/")
    owner_repo = "/".join(owner_repo.split("/")[:2])
    return f"https://api.github.com/repos/{owner_repo}/releases"


def fetch(url: str, *, limit: int = 10, opener=None) -> ConnectorResult:
    opener = opener or open_url
    request = Request(
        _api_url(url),
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": ingestion_user_agent(),
        },
    )
    with opener(request, timeout=20) as response:
        payload = json.loads(response.read().decode("utf-8"))

    items: list[FetchedItem] = []
    for release in payload[:limit]:
        title = release.get("name") or release.get("tag_name") or "GitHub release"
        body = release.get("body")
        items.append(
            FetchedItem(
                url=release.get("html_url") or url,
                title=title,
                text=body,
                snippet=body[:280] if isinstance(body, str) else None,
                author=(release.get("author") or {}).get("login"),
                published_at=_parse_date(release.get("published_at") or release.get("created_at")),
                metadata={"connector": "github_releases", "tagName": release.get("tag_name")},
            )
        )
    return ConnectorResult(items=items)
