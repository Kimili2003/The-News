from datetime import datetime
from hashlib import sha256

from sqlalchemy.orm import Session

from app.models import DataOrigin, RawItem, RawItemReviewStatus, Source
from app.services.ingestion import deduplicator
from app.services.ingestion.types import FetchedItem


class NormalizationError(ValueError):
    pass


def _hash(value: str) -> str:
    return sha256(value.encode("utf-8")).hexdigest()


def _normalized_text(*parts: str | None) -> str:
    return "\n".join(part.strip() for part in parts if part and part.strip())


def raw_hash_for(source: Source, item: FetchedItem, canonical_url: str) -> str:
    return _hash(_normalized_text(str(source.id), canonical_url, item.title, item.text, item.snippet))


def _validate_item(item: FetchedItem) -> None:
    if not isinstance(item.url, str) or not item.url.strip():
        raise NormalizationError("malformed_fetched_item_missing_url")
    if not isinstance(item.title, str) or not item.title.strip():
        raise NormalizationError("malformed_fetched_item_missing_title")


def normalize_and_store(
    db: Session,
    *,
    source: Source,
    item: FetchedItem,
    pipeline_run_id: object | None = None,
    data_origin: DataOrigin = DataOrigin.real_ingestion,
) -> tuple[RawItem, bool, str | None]:
    analysis = analyze_fetched_item(db, source=source, item=item)
    if analysis["duplicateRawItem"] is not None:
        duplicate = analysis["duplicateRawItem"]
        return duplicate, False, "exact_duplicate"

    raw_item = RawItem(
        source_id=source.id,
        url=item.url,
        canonical_url=analysis["canonicalUrl"],
        title=item.title.strip() or "Untitled raw item",
        snippet=analysis["snippet"],
        raw_text=analysis["text"] or None,
        author=item.author,
        published_at=item.published_at,
        fetched_at=analysis["fetchedAt"],
        language="en",
        raw_hash=analysis["rawHash"],
        content_hash=analysis["contentHash"],
        source_type=source.source_type,
        ingestion_metadata=analysis["ingestionMetadata"],
        review_status=RawItemReviewStatus.pending,
        pipeline_run_id=pipeline_run_id,
        data_origin=data_origin,
    )
    db.add(raw_item)
    db.flush()
    return raw_item, True, None


def analyze_fetched_item(db: Session, *, source: Source, item: FetchedItem) -> dict:
    _validate_item(item)
    canonical_url = deduplicator.canonicalize_url(item.url)
    text = _normalized_text(item.text)
    snippet = item.snippet or (text[:280] if text else None)
    raw_hash = raw_hash_for(source, item, canonical_url)
    content_hash = _hash(_normalized_text(item.title, text, snippet)) if _normalized_text(item.title, text, snippet) else None
    duplicate = deduplicator.find_exact_duplicate(db, canonical_url=canonical_url, raw_hash=raw_hash, content_hash=content_hash)
    fetched_at = datetime.utcnow()
    candidates = [] if duplicate is not None else deduplicator.find_duplicate_candidates(
        db,
        title=item.title,
        canonical_url=canonical_url,
        raw_hash=raw_hash,
        source_id=source.id,
        reference_time=item.published_at or fetched_at,
    )
    metadata = {
        **item.metadata,
        "dataOrigin": DataOrigin.real_ingestion.value,
        "duplicateCandidates": [
            {"rawItemId": str(candidate["raw_item"].id), "reason": candidate["reason"], "score": candidate["score"]}
            for candidate in candidates
        ],
        "sourceCanConfirmFacts": bool(source.registry.can_confirm_facts) if source.registry else False,
        "sourceCanGenerateSignals": bool(source.registry.can_generate_signals) if source.registry else False,
    }
    if source.source_type.value in {"forum", "social"}:
        metadata["factConfirmationAllowed"] = False
        metadata["classificationBoundary"] = "community_signal_only"
    return {
        "canonicalUrl": canonical_url,
        "text": text,
        "snippet": snippet,
        "rawHash": raw_hash,
        "contentHash": content_hash,
        "fetchedAt": fetched_at,
        "duplicateRawItem": duplicate,
        "duplicateCandidates": metadata["duplicateCandidates"],
        "ingestionMetadata": metadata,
    }
