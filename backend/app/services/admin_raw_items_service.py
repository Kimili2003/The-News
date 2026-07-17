from datetime import datetime
from uuid import UUID

from sqlalchemy.orm import Session, joinedload

from app.api.errors import api_error
from app.api.schemas import RawItemAttachToEventRequest, RawItemCreateEventCandidateRequest, RawItemPatchRequest
from app.api.serializers import raw_item_item
from app.models import DataOrigin, Event, EventItem, EventStatus, RawItem, RawItemReviewStatus, SourceType
from app.services.ingestion import deduplicator


def _raw_item_or_404(db: Session, raw_item_id: UUID) -> RawItem:
    item = db.get(RawItem, raw_item_id)
    if item is None:
        raise api_error(404, "RAW_ITEM_NOT_FOUND", "Raw item was not found.", {"rawItemId": str(raw_item_id)})
    return item


def list_raw_items(
    db: Session,
    *,
    limit: int,
    offset: int,
    review_status: RawItemReviewStatus | None = None,
    data_origin: DataOrigin | None = None,
    source_type: SourceType | None = None,
    source_id: UUID | None = None,
) -> dict:
    query = db.query(RawItem).options(joinedload(RawItem.source))
    if review_status is not None:
        query = query.filter(RawItem.review_status == review_status)
    if data_origin is not None:
        query = query.filter(RawItem.data_origin == data_origin)
    if source_type is not None:
        query = query.filter(RawItem.source_type == source_type)
    if source_id is not None:
        query = query.filter(RawItem.source_id == source_id)
    total = query.count()
    items = query.order_by(RawItem.fetched_at.desc(), RawItem.created_at.desc()).offset(offset).limit(limit).all()
    return {"items": [raw_item_item(item) for item in items], "limit": limit, "offset": offset, "total": total}


def get_raw_item(db: Session, raw_item_id: UUID) -> dict:
    return {"rawItem": raw_item_item(_raw_item_or_404(db, raw_item_id))}


def update_raw_item(db: Session, raw_item_id: UUID, payload: RawItemPatchRequest) -> dict:
    item = _raw_item_or_404(db, raw_item_id)
    values = payload.model_dump(exclude_unset=True)
    field_map = {
        "rawText": "raw_text",
        "reviewStatus": "review_status",
        "reviewNotes": "review_notes",
    }
    for key, value in values.items():
        setattr(item, field_map.get(key, key), value)
    if "reviewStatus" in values and item.review_status == RawItemReviewStatus.reviewed:
        item.reviewed_at = datetime.utcnow()
    db.commit()
    db.refresh(item)
    return {"rawItem": raw_item_item(item)}


def ignore_raw_item(db: Session, raw_item_id: UUID) -> dict:
    item = _raw_item_or_404(db, raw_item_id)
    item.review_status = RawItemReviewStatus.ignored
    item.ignored_at = datetime.utcnow()
    db.commit()
    db.refresh(item)
    return {"rawItem": raw_item_item(item)}


def create_event_candidate(db: Session, raw_item_id: UUID, payload: RawItemCreateEventCandidateRequest) -> dict:
    item = _raw_item_or_404(db, raw_item_id)
    event = Event(
        title=payload.title or item.title,
        summary=payload.summary or item.snippet or "Candidate event created from reviewed raw item.",
        category=payload.category,
        status=EventStatus.reported,
        importance_score=0,
        confidence_score=0,
        signal_score=0,
        first_seen_at=item.published_at or item.fetched_at,
        last_updated_at=item.fetched_at,
        data_origin=item.data_origin,
    )
    db.add(event)
    db.flush()
    db.add(EventItem(event_id=event.id, raw_item_id=item.id, relevance_score=80))
    item.review_status = RawItemReviewStatus.event_candidate_created
    item.reviewed_at = datetime.utcnow()
    db.commit()
    return {"eventId": event.id, "rawItemId": item.id, "status": event.status}


def attach_to_event(db: Session, raw_item_id: UUID, payload: RawItemAttachToEventRequest) -> dict:
    item = _raw_item_or_404(db, raw_item_id)
    event = db.get(Event, payload.eventId)
    if event is None:
        raise api_error(404, "EVENT_NOT_FOUND", "Event was not found.", {"eventId": str(payload.eventId)})
    existing = db.get(EventItem, {"event_id": payload.eventId, "raw_item_id": raw_item_id})
    if existing is None:
        db.add(EventItem(event_id=payload.eventId, raw_item_id=raw_item_id, relevance_score=payload.relevanceScore))
    else:
        existing.relevance_score = payload.relevanceScore
    item.review_status = RawItemReviewStatus.attached_to_event
    item.reviewed_at = datetime.utcnow()
    db.commit()
    return {"eventId": payload.eventId, "rawItemId": raw_item_id, "relevanceScore": payload.relevanceScore}


def duplicates_for_raw_item(db: Session, raw_item_id: UUID) -> dict:
    item = _raw_item_or_404(db, raw_item_id)
    candidates = deduplicator.find_duplicate_candidates(
        db,
        title=item.title,
        canonical_url=item.canonical_url or deduplicator.canonicalize_url(item.url),
        raw_hash=item.raw_hash or "",
        source_id=item.source_id,
        reference_time=item.published_at or item.fetched_at or item.created_at,
    )
    return {
        "rawItemId": item.id,
        "items": [
            {"rawItem": raw_item_item(candidate["raw_item"]), "reason": candidate["reason"], "score": candidate["score"]}
            for candidate in candidates
            if candidate["raw_item"].id != item.id
        ],
    }
