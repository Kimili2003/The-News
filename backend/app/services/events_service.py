from datetime import datetime
from uuid import UUID

from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.api.errors import api_error
from app.api.serializers import claim_item, entity_ref, event_list_item, evidence_item, source_type_counts, timeline_item
from app.models import Claim, ClaimStatus, Entity, Event, EventEntity, EventItem, Evidence, RawItem, Source, TimelineItem
from app.models.enums import EventStatus, SourceType
from app.services.clustering.related_event_detector import related_events
from app.services.data_origin_guard import claim_lineage_allowed, event_lineage_allowed, evidence_lineage_allowed, query_without_dev_origins, raw_item_lineage_allowed


def _event_or_404(db: Session, event_id: UUID) -> Event:
    event = db.get(Event, event_id)
    if event is None or not event_lineage_allowed(event):
        raise api_error(404, "EVENT_NOT_FOUND", "Event was not found.", {"eventId": str(event_id)})
    return event


def _event_sources(event: Event) -> list[Source]:
    sources: dict[UUID, Source] = {}
    for event_item in event.event_items:
        if event_item.raw_item and raw_item_lineage_allowed(event_item.raw_item) and event_item.raw_item.source:
            sources[event_item.raw_item.source.id] = event_item.raw_item.source
    for claim in event.claims:
        if not claim_lineage_allowed(claim):
            continue
        for evidence in claim.evidence_items:
            if evidence_lineage_allowed(evidence) and evidence.source:
                sources[evidence.source.id] = evidence.source
    return list(sources.values())


def _event_counts(event: Event) -> tuple[int, int, int, int]:
    claims = [claim for claim in event.claims if claim_lineage_allowed(claim)]
    evidence_items = [evidence for claim in claims for evidence in claim.evidence_items if evidence_lineage_allowed(evidence)]
    claim_count = len(claims)
    source_ids = {evidence.source_id for evidence in evidence_items}
    source_ids.update(
        event_item.raw_item.source_id
        for event_item in event.event_items
        if event_item.raw_item and raw_item_lineage_allowed(event_item.raw_item)
    )
    disputed_claim_count = sum(
        1 for claim in claims if claim.status in {ClaimStatus.disputed, ClaimStatus.contradicted}
    )
    return claim_count, len(evidence_items), len(source_ids), disputed_claim_count


def list_events(
    db: Session,
    *,
    category: str | None,
    status: EventStatus | None,
    min_confidence: float | None,
    min_signal: float | None,
    source_type: SourceType | None,
    entity: str | None,
    date_from: datetime | None,
    date_to: datetime | None,
    limit: int,
    offset: int,
) -> dict:
    query = query_without_dev_origins(db.query(Event), Event)
    if category:
        query = query.filter(Event.category == category)
    if status:
        query = query.filter(Event.status == status)
    if min_confidence is not None:
        query = query.filter(Event.confidence_score >= min_confidence)
    if min_signal is not None:
        query = query.filter(Event.signal_score >= min_signal)
    if date_from is not None:
        query = query.filter(Event.first_seen_at >= date_from)
    if date_to is not None:
        query = query.filter(Event.last_updated_at <= date_to)
    if source_type:
        query = (
            query.outerjoin(Event.event_items)
            .outerjoin(EventItem.raw_item)
            .outerjoin(Event.claims)
            .outerjoin(Claim.evidence_items)
            .outerjoin(Evidence.source)
            .filter(or_(RawItem.source_type == source_type, Source.source_type == source_type))
            .distinct()
        )
    if entity:
        query = query.join(Event.event_entities).join(EventEntity.entity)
        try:
            entity_id = UUID(entity)
            query = query.filter(Entity.id == entity_id)
        except ValueError:
            query = query.filter(Entity.name.ilike(f"%{entity}%"))
        query = query.distinct()

    total = query.count()
    events = query.order_by(Event.last_updated_at.desc().nullslast(), Event.created_at.desc()).offset(offset).limit(limit).all()
    return {
        "items": [event_list_item(event, *_event_counts(event)) for event in events],
        "limit": limit,
        "offset": offset,
        "total": total,
    }


def get_event_detail(db: Session, event_id: UUID) -> dict:
    event = _event_or_404(db, event_id)
    summary = source_type_counts()
    for source in _event_sources(event):
        summary[source.source_type.value] += 1

    return {
        "id": event.id,
        "title": event.title,
        "summary": event.summary,
        "category": event.category,
        "status": event.status,
        "importanceScore": float(event.importance_score),
        "confidenceScore": float(event.confidence_score),
        "signalScore": float(event.signal_score),
        "firstSeenAt": event.first_seen_at,
        "lastUpdatedAt": event.last_updated_at,
        "createdAt": event.created_at,
        "updatedAt": event.updated_at,
        "entities": [entity_ref(link.entity, link.role) for link in event.event_entities],
        "sourceSummary": summary,
    }


def list_event_claims(db: Session, event_id: UUID, claim_type=None, status=None, min_confidence: float | None = None) -> dict:
    _event_or_404(db, event_id)
    query = query_without_dev_origins(db.query(Claim), Claim).filter(Claim.event_id == event_id)
    if claim_type:
        query = query.filter(Claim.claim_type == claim_type)
    if status:
        query = query.filter(Claim.status == status)
    if min_confidence is not None:
        query = query.filter(Claim.confidence_score >= min_confidence)
    return {"eventId": event_id, "items": [claim_item(claim) for claim in query.all()]}


def list_event_evidence(db: Session, event_id: UUID) -> dict:
    _event_or_404(db, event_id)
    items = [
        item
        for item in db.query(Evidence).join(Claim).filter(Claim.event_id == event_id).all()
        if evidence_lineage_allowed(item)
    ]
    return {"eventId": event_id, "items": [evidence_item(item) for item in items]}


def list_event_timeline(db: Session, event_id: UUID) -> dict:
    _event_or_404(db, event_id)
    query = query_without_dev_origins(db.query(TimelineItem), TimelineItem)
    items = query.filter(TimelineItem.event_id == event_id).order_by(TimelineItem.happened_at.asc()).all()
    return {"eventId": event_id, "items": [timeline_item(item) for item in items]}


def list_related_events(db: Session, event_id: UUID, limit: int) -> dict:
    event = _event_or_404(db, event_id)
    return {"eventId": event_id, "items": related_events(db, event, limit=limit)}
