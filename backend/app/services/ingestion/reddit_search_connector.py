"""Reddit search connector — community / forum coverage for any query.

Uses Reddit's OAuth API with application-only credentials::

    https://oauth.reddit.com/search?q=<query>&limit=25

Set ``REDDIT_CLIENT_ID`` and ``REDDIT_CLIENT_SECRET`` in the trusted backend
environment. Credentials are sent only to Reddit's token endpoint and are
never included in URLs, logs, persisted metadata, or browser configuration.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import threading
import time
from datetime import datetime, timezone
from urllib.parse import urlencode
from urllib.request import Request

from app.services.ingestion.http import ingestion_user_agent, open_url
from app.services.ingestion.types import ConnectorResult, FetchedItem

_TOKEN_LOCK = threading.Lock()
_TOKEN_CACHE: tuple[str, str, float] | None = None


def credentials_configured() -> bool:
    return bool(os.getenv("REDDIT_CLIENT_ID", "").strip() and os.getenv("REDDIT_CLIENT_SECRET", "").strip())


def _access_token(opener) -> str:
    global _TOKEN_CACHE
    client_id = os.getenv("REDDIT_CLIENT_ID", "").strip()
    client_secret = os.getenv("REDDIT_CLIENT_SECRET", "").strip()
    credential_key = hashlib.sha256(f"{client_id}\0{client_secret}".encode("utf-8")).hexdigest()
    now = time.monotonic()
    with _TOKEN_LOCK:
        if _TOKEN_CACHE is not None and _TOKEN_CACHE[0] == credential_key and _TOKEN_CACHE[2] > now:
            return _TOKEN_CACHE[1]

        encoded = base64.b64encode(f"{client_id}:{client_secret}".encode("utf-8")).decode("ascii")
        request = Request(
            "https://www.reddit.com/api/v1/access_token",
            data=urlencode({"grant_type": "client_credentials"}).encode("ascii"),
            method="POST",
            headers={
                "Authorization": f"Basic {encoded}",
                "Content-Type": "application/x-www-form-urlencoded",
                "User-Agent": ingestion_user_agent(),
                "Accept": "application/json",
            },
        )
        with opener(request, timeout=15) as response:
            payload = json.loads(response.read())
        token = payload.get("access_token")
        if not token:
            raise ValueError("Reddit did not return an access token.")
        expires_in = max(60, int(payload.get("expires_in") or 3600))
        _TOKEN_CACHE = (
            credential_key,
            token,
            time.monotonic() + max(30, expires_in - 60),
        )
        return token


def _reset_token_cache_for_tests() -> None:
    global _TOKEN_CACHE
    with _TOKEN_LOCK:
        _TOKEN_CACHE = None


def fetch(url: str, *, limit: int = 25, opener=None) -> ConnectorResult:
    opener = opener or open_url
    query = url
    if not credentials_configured():
        return ConnectorResult(
            items=[],
            skipped=True,
            message=("Reddit search requires REDDIT_CLIENT_ID and REDDIT_CLIENT_SECRET in the backend environment."),
        )
    params = urlencode(
        {
            "q": query,
            "limit": str(min(max(limit, 1), 25)),
            "sort": "relevance",
            "t": "year",
            "type": "link",
            "raw_json": "1",
        }
    )
    try:
        token = _access_token(opener)
        request = Request(
            f"https://oauth.reddit.com/search?{params}",
            headers={
                "Authorization": f"Bearer {token}",
                "User-Agent": ingestion_user_agent(),
                "Accept": "application/json",
            },
        )
        with opener(request, timeout=15) as response:
            data = json.loads(response.read())
    except Exception as exc:  # noqa: BLE001
        return ConnectorResult(
            items=[],
            skipped=True,
            message=f"reddit OAuth search failed: {type(exc).__name__}",
        )

    children = (data.get("data") or {}).get("children") or []
    items: list[FetchedItem] = []
    for child in children[:limit]:
        post = child.get("data") or {}
        title = post.get("title") or "Untitled"
        # External link if present, else permalink to the discussion
        link = post.get("url_overridden_by_dest") or f"https://reddit.com{post.get('permalink', '')}"
        snippet = (post.get("selftext") or "")[:480]
        created_utc = post.get("created_utc")
        published = datetime.fromtimestamp(float(created_utc), tz=timezone.utc) if created_utc else None
        items.append(
            FetchedItem(
                url=link,
                title=title[:300],
                snippet=snippet,
                author=post.get("author"),
                published_at=published,
                metadata={
                    "discovery": "reddit",
                    "subreddit": post.get("subreddit"),
                    "score": post.get("score"),
                    "num_comments": post.get("num_comments"),
                    "permalink": f"https://reddit.com{post.get('permalink', '')}",
                },
            )
        )
    return ConnectorResult(items=items)
