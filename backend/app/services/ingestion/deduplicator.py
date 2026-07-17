from difflib import SequenceMatcher
from datetime import datetime, timedelta
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from uuid import UUID

from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.models import RawItem

TRACKING_PARAMS = {"utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content", "fbclid", "gclid"}
SIMILAR_TITLE_WINDOW = timedelta(days=3)


def canonicalize_url(url: str) -> str:
    parts = urlsplit(url.strip())
    query = urlencode([(key, value) for key, value in parse_qsl(parts.query, keep_blank_values=True) if key not in TRACKING_PARAMS])
    netloc = parts.netloc.lower()
    path = parts.path.rstrip("/") or "/"
    return urlunsplit((parts.scheme.lower(), netloc, path, query, ""))


def title_similarity(left: str, right: str) -> float:
    return SequenceMatcher(None, " ".join(left.lower().split()), " ".join(right.lower().split())).ratio()


def find_exact_duplicate(db: Session, *, canonical_url: str, raw_hash: str, content_hash: str | None = None) -> RawItem | None:
    filters = [RawItem.canonical_url == canonical_url, RawItem.raw_hash == raw_hash]
    if content_hash:
        filters.append(RawItem.content_hash == content_hash)
    return db.query(RawItem).filter(or_(*filters)).order_by(RawItem.created_at.asc()).first()


def _item_time(item: RawItem) -> datetime:
    return item.published_at or item.fetched_at or item.created_at


def _within_window(left: datetime, right: datetime, window: timedelta) -> bool:
    return abs(left - right) <= window


def find_duplicate_candidates(
    db: Session,
    *,
    title: str,
    canonical_url: str,
    raw_hash: str,
    source_id: UUID | object | None = None,
    reference_time: datetime | None = None,
    time_window: timedelta = SIMILAR_TITLE_WINDOW,
    limit: int = 10,
) -> list[dict]:
    candidates: list[dict] = []
    exact = db.query(RawItem).filter(or_(RawItem.canonical_url == canonical_url, RawItem.raw_hash == raw_hash)).limit(limit).all()
    for item in exact:
        reason = "canonical_url" if item.canonical_url == canonical_url else "raw_hash"
        candidates.append({"raw_item": item, "reason": reason, "score": 1.0})

    if len(candidates) >= limit:
        return candidates[:limit]

    if source_id is None:
        return candidates

    reference_time = reference_time or datetime.utcnow()
    recent = db.query(RawItem).filter(RawItem.source_id == source_id).order_by(RawItem.created_at.desc()).limit(100).all()
    seen = {candidate["raw_item"].id for candidate in candidates}
    for item in recent:
        if item.id in seen:
            continue
        if not _within_window(reference_time, _item_time(item), time_window):
            continue
        score = title_similarity(title, item.title)
        if score >= 0.88:
            candidates.append({"raw_item": item, "reason": "similar_title", "score": round(score, 3)})
            seen.add(item.id)
        if len(candidates) >= limit:
            break
    return candidates
