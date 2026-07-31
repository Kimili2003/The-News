from __future__ import annotations

from sqlalchemy.orm import Session

from app.core.time import as_utc, utc_now
from app.models import (
    ClaimStatus,
    Event,
    EvidenceGapStatus,
    SourceType,
    SupportType,
    TimelineItem,
)

GENERATED_TYPES = {
    "first_seen",
    "community_signal",
    "media_report",
    "official_statement",
    "confirmation",
    "denial",
    "contradiction",
    "follow_up",
    "status_change",
    "evidence_gap_update",
}


def rebuild_event_timeline(db: Session, event: Event) -> list[TimelineItem]:
    db.query(TimelineItem).filter(TimelineItem.event_id == event.id, TimelineItem.timeline_type.in_(GENERATED_TYPES)).delete(
        synchronize_session=False
    )
    items: list[TimelineItem] = []
    raw_items = [link.raw_item for link in event.event_items if link.raw_item]
    if raw_items:
        first = min(raw_items, key=lambda raw: as_utc(_raw_time(raw)))
        items.append(
            _item(
                event,
                "first_seen",
                first.published_at or first.fetched_at or first.created_at,
                f"First reviewed source item seen: {first.title}",
                source_id=first.source_id,
                raw_item_id=first.id,
                confidence_score=event.confidence_score,
            )
        )
        media = _first_raw_by_source_type(raw_items, {SourceType.news, SourceType.academic})
        if media:
            items.append(
                _item(
                    event,
                    "media_report",
                    _raw_time(media),
                    f"Media or independent report published: {media.title}",
                    media.source_id,
                    media.id,
                    None,
                    None,
                    event.confidence_score,
                )
            )
        official = _first_raw_by_source_type(raw_items, {SourceType.official, SourceType.company, SourceType.government})
        if official:
            items.append(
                _item(
                    event,
                    "official_statement",
                    _raw_time(official),
                    f"Official statement published: {official.title}",
                    official.source_id,
                    official.id,
                    None,
                    None,
                    event.confidence_score,
                )
            )
        follow_up = _first_follow_up(raw_items)
        if follow_up:
            items.append(
                _item(
                    event,
                    "follow_up",
                    _raw_time(follow_up),
                    f"Follow-up source item published: {follow_up.title}",
                    follow_up.source_id,
                    follow_up.id,
                    None,
                    None,
                    event.confidence_score,
                )
            )

    signals = [signal for signal in event.community_signals if signal.first_seen_at or signal.created_at]
    if signals:
        signal = min(
            signals,
            key=lambda item: as_utc(item.first_seen_at or item.created_at),
        )
        items.append(
            _item(
                event,
                "community_signal",
                signal.first_seen_at or signal.created_at,
                f"Community signal observed: {signal.topic}",
                source_id=signal.source_id,
                confidence_score=signal.credibility_score,
            )
        )

    for claim in event.claims:
        for evidence in claim.evidence_items:
            happened_at = evidence.extracted_at
            if evidence.raw_item:
                happened_at = evidence.raw_item.published_at or evidence.raw_item.fetched_at or evidence.extracted_at
            if evidence.support_type in {SupportType.primary_evidence, SupportType.supports} and claim.status == ClaimStatus.confirmed:
                timeline_type = "confirmation"
                description = f"Claim confirmed: {claim.text}"
            elif evidence.support_type == SupportType.contradicts:
                timeline_type = (
                    "denial"
                    if evidence.source and evidence.source.source_type in {SourceType.official, SourceType.company, SourceType.government}
                    else "contradiction"
                )
                description = f"Contradictory evidence found: {claim.text}"
            else:
                continue
            items.append(
                _item(
                    event,
                    timeline_type,
                    happened_at,
                    description,
                    evidence.source_id,
                    evidence.raw_item_id,
                    claim.id,
                    evidence.id,
                    claim.confidence_score,
                )
            )
        for gap in claim.evidence_gaps:
            if gap.status == EvidenceGapStatus.resolved and gap.resolved_at:
                items.append(
                    _item(
                        event,
                        "evidence_gap_update",
                        gap.resolved_at,
                        f"Evidence gap resolved: {gap.description}",
                        claim_id=claim.id,
                        confidence_score=claim.confidence_score,
                    )
                )

    items.append(
        _item(
            event,
            "status_change",
            event.updated_at or utc_now(),
            f"Lifecycle status is {event.status.value}.",
            confidence_score=event.confidence_score,
        )
    )
    items.sort(key=lambda item: as_utc(item.happened_at or item.created_at))
    db.add_all(items)
    db.flush()
    return items


def _item(
    event: Event,
    timeline_type: str,
    happened_at,
    description: str,
    source_id=None,
    raw_item_id=None,
    claim_id=None,
    evidence_id=None,
    confidence_score=0,
) -> TimelineItem:
    return TimelineItem(
        event_id=event.id,
        happened_at=as_utc(happened_at),
        description=description,
        source_id=source_id,
        raw_item_id=raw_item_id,
        claim_id=claim_id,
        evidence_id=evidence_id,
        confidence_score=confidence_score or 0,
        timeline_type=timeline_type,
        data_origin=event.data_origin,
    )


def _raw_time(raw_item):
    return raw_item.published_at or raw_item.fetched_at or raw_item.created_at


def _first_raw_by_source_type(raw_items, source_types):
    matching = [raw for raw in raw_items if raw.source_type in source_types]
    return min(matching, key=lambda raw: as_utc(_raw_time(raw))) if matching else None


def _first_follow_up(raw_items):
    matching = [raw for raw in raw_items if any(term in (raw.title or "").lower() for term in ["follow", "update", "resolved", "response"])]
    return min(matching, key=lambda raw: as_utc(_raw_time(raw))) if matching else None
