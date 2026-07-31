"""Hugging Face Hub search — engineering activity for ML models / datasets.

Endpoint::

    https://huggingface.co/api/models?search=<q>&limit=<n>
    https://huggingface.co/api/datasets?search=<q>&limit=<n>

No API key required. Returns published models/datasets which are themselves
primary engineering artefacts.
"""

from __future__ import annotations

import json
from datetime import datetime
from urllib.parse import quote_plus

from app.services.ingestion.http import ingestion_user_agent, open_url
from app.services.ingestion.types import ConnectorResult, FetchedItem


def fetch(url: str, *, limit: int = 10, opener=None) -> ConnectorResult:
    opener = opener or open_url
    query = url
    api_url = f"https://huggingface.co/api/models?search={quote_plus(query)}&limit={min(limit, 20)}&full=true"
    headers = {"Accept": "application/json", "User-Agent": ingestion_user_agent()}
    try:
        with opener(api_url, timeout=15, headers=headers) as response:
            models = json.loads(response.read())
    except Exception as exc:  # noqa: BLE001
        return ConnectorResult(
            items=[],
            skipped=True,
            message=f"huggingface failed: {type(exc).__name__}",
        )

    items: list[FetchedItem] = []
    for m in (models or [])[:limit]:
        model_id = m.get("id") or m.get("modelId")
        if not model_id:
            continue
        link = f"https://huggingface.co/{model_id}"
        title = model_id
        card_data = m.get("cardData") or {}
        snippet_parts = []
        if m.get("pipeline_tag"):
            snippet_parts.append(f"pipeline: {m['pipeline_tag']}")
        if m.get("library_name"):
            snippet_parts.append(f"library: {m['library_name']}")
        if m.get("downloads") is not None:
            snippet_parts.append(f"downloads: {m['downloads']:,}")
        if m.get("likes") is not None:
            snippet_parts.append(f"likes: {m['likes']}")
        license_ = card_data.get("license") if isinstance(card_data, dict) else None
        if license_:
            snippet_parts.append(f"license: {license_}")
        snippet = " · ".join(snippet_parts)[:480]
        last_modified = m.get("lastModified") or m.get("last_modified")
        published = _parse_dt(last_modified)
        items.append(
            FetchedItem(
                url=link,
                title=title[:300],
                snippet=snippet,
                author=m.get("author"),
                published_at=published,
                metadata={
                    "discovery": "huggingface",
                    "pipeline_tag": m.get("pipeline_tag"),
                    "downloads": m.get("downloads"),
                    "likes": m.get("likes"),
                },
            )
        )
    return ConnectorResult(items=items)


def _parse_dt(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
