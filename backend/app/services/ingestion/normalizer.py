import ipaddress
from hashlib import sha256
from urllib.parse import urlsplit

from sqlalchemy.orm import Session

from app.core.time import utc_now
from app.models import DataOrigin, RawItem, RawItemReviewStatus, Source
from app.services.ingestion import deduplicator, sanitizer
from app.services.ingestion.types import FetchedItem


class NormalizationError(ValueError):
    pass


MAX_ITEM_URL_CHARS = 2_000
MAX_ITEM_TITLE_CHARS = 300
MAX_ITEM_SNIPPET_CHARS = 4_000
MAX_ITEM_TEXT_CHARS = 100_000
MAX_ITEM_AUTHOR_CHARS = 500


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
    if not is_safe_item_url(item.url):
        raise NormalizationError("malformed_fetched_item_unsafe_url")


def is_safe_item_url(value: str) -> bool:
    """Reject browser-dangerous and local-network links before persistence."""
    try:
        parsed = urlsplit(value.strip())
        if (
            parsed.scheme.lower() not in {"http", "https"}
            or not parsed.hostname
            or parsed.username is not None
            or parsed.password is not None
        ):
            return False
        hostname = parsed.hostname.rstrip(".").lower()
        if hostname == "localhost" or hostname.endswith((".localhost", ".local", ".internal", ".lan")):
            return False
        labels = hostname.split(".")
        if hostname.isdigit() or all(label.isdigit() for label in labels):
            return False
        if any(label.lower().startswith("0x") for label in labels):
            return False
        try:
            return ipaddress.ip_address(hostname).is_global
        except ValueError:
            return True
    except ValueError:
        return False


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
        url=analysis["normalizedUrl"],
        canonical_url=analysis["canonicalUrl"][:MAX_ITEM_URL_CHARS],
        title=(item.title.strip() or "Untitled raw item")[:MAX_ITEM_TITLE_CHARS],
        snippet=analysis["snippet"],
        raw_text=analysis["text"] or None,
        author=item.author[:MAX_ITEM_AUTHOR_CHARS] if item.author else None,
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
    normalized_url = sanitizer.sanitize_url_for_persistence(item.url)[:MAX_ITEM_URL_CHARS]
    canonical_url = deduplicator.canonicalize_url(normalized_url)[:MAX_ITEM_URL_CHARS]
    text = _normalized_text(item.text)[:MAX_ITEM_TEXT_CHARS]
    snippet_value = item.snippet or (text[:280] if text else None)
    snippet = snippet_value[:MAX_ITEM_SNIPPET_CHARS] if isinstance(snippet_value, str) else None
    bounded_item = FetchedItem(
        url=normalized_url,
        title=item.title.strip()[:MAX_ITEM_TITLE_CHARS],
        text=text or None,
        snippet=snippet,
        author=(item.author[:MAX_ITEM_AUTHOR_CHARS] if isinstance(item.author, str) else None),
        published_at=item.published_at,
        metadata=item.metadata,
    )
    raw_hash = raw_hash_for(source, bounded_item, canonical_url)
    content_value = _normalized_text(
        bounded_item.title,
        bounded_item.text,
        bounded_item.snippet,
    )
    content_hash = _hash(content_value) if content_value else None
    duplicate = deduplicator.find_exact_duplicate(db, canonical_url=canonical_url, raw_hash=raw_hash, content_hash=content_hash)
    fetched_at = utc_now()
    candidates = (
        []
        if duplicate is not None
        else deduplicator.find_duplicate_candidates(
            db,
            title=bounded_item.title,
            canonical_url=canonical_url,
            raw_hash=raw_hash,
            source_id=source.id,
            reference_time=item.published_at or fetched_at,
        )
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
        "normalizedUrl": normalized_url,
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
