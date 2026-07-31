from uuid import UUID

from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.api.serializers import claim_item, event_list_item, number
from app.models import Claim, ClaimEntity, Entity, Event, EventEntity, Evidence, Source, Watchlist, WatchlistItem, WatchlistMatch
from app.models.enums import WatchlistMatchedObjectType, WatchlistMatchMode, WatchlistTargetType
from app.services import events_service
from app.services.data_origin_guard import claim_lineage_allowed, event_lineage_allowed, evidence_lineage_allowed, raw_item_lineage_allowed
from app.services.personalization.personalization_audit_logger import log_personalization_action
from app.services.personalization.watchlist_service import watchlist_or_404

BROAD_KEYWORDS = {"ai", "tech", "policy", "model", "paper", "source", "company", "robot", "robotics"}
ENTITY_TARGETS = {
    WatchlistTargetType.entity,
    WatchlistTargetType.company,
    WatchlistTargetType.person,
    WatchlistTargetType.technology,
    WatchlistTargetType.policy,
    WatchlistTargetType.paper,
    WatchlistTargetType.lab,
    WatchlistTargetType.product,
    WatchlistTargetType.model,
    WatchlistTargetType.repo,
    WatchlistTargetType.organization,
}


def recompute_matches(db: Session, watchlist_id: UUID) -> dict:
    watchlist = watchlist_or_404(db, watchlist_id)
    db.query(WatchlistMatch).filter(WatchlistMatch.watchlist_id == watchlist.id).delete(synchronize_session=False)
    matches = find_matches(db, watchlist)
    for match in matches:
        db.add(
            WatchlistMatch(
                watchlist_id=watchlist.id,
                watchlist_item_id=match["watchlistItemId"],
                target_type=match["targetType"],
                target_value=match["targetValue"],
                matched_object_type=match["matchedObjectType"],
                matched_object_id=match["matchedObjectId"],
                match_mode=match["matchMode"],
                match_score=match["matchScore"],
                match_reasons=match["matchReasons"],
            )
        )
    log_personalization_action(
        db, watchlist_id=watchlist.id, action="watchlist_matches_recomputed", summary=f"Recomputed {len(matches)} matches."
    )
    db.commit()
    stored = (
        db.query(WatchlistMatch)
        .filter(WatchlistMatch.watchlist_id == watchlist.id)
        .order_by(WatchlistMatch.match_score.desc(), WatchlistMatch.created_at.desc())
        .all()
    )
    return {"watchlistId": watchlist.id, "items": [match_payload(match) for match in stored], "total": len(stored)}


def list_matches(db: Session, watchlist_id: UUID) -> dict:
    watchlist = watchlist_or_404(db, watchlist_id)
    matches = (
        db.query(WatchlistMatch)
        .filter(WatchlistMatch.watchlist_id == watchlist.id)
        .order_by(WatchlistMatch.match_score.desc(), WatchlistMatch.created_at.desc())
        .all()
    )
    if not matches and watchlist.items:
        return recompute_matches(db, watchlist.id)
    return {"watchlistId": watchlist.id, "items": [match_payload(match) for match in matches], "total": len(matches)}


def find_matches(db: Session, watchlist: Watchlist) -> list[dict]:
    matches: dict[tuple[UUID, WatchlistMatchedObjectType, UUID], dict] = {}
    for item in watchlist.items:
        for match in _matches_for_item(db, item):
            key = (match["watchlistItemId"], match["matchedObjectType"], match["matchedObjectId"])
            current = matches.get(key)
            if current is None or match["matchScore"] > current["matchScore"]:
                matches[key] = match
    return sorted(matches.values(), key=lambda item: item["matchScore"], reverse=True)


def event_ids_for_watchlist(db: Session, watchlist_id: UUID) -> set[UUID]:
    return {
        match.matched_object_id
        for match in _stored_or_fresh_matches(db, watchlist_id)
        if match.matched_object_type == WatchlistMatchedObjectType.event
    }


def claim_ids_for_watchlist(db: Session, watchlist_id: UUID) -> set[UUID]:
    ids = {
        match.matched_object_id
        for match in _stored_or_fresh_matches(db, watchlist_id)
        if match.matched_object_type == WatchlistMatchedObjectType.claim
    }
    event_ids = event_ids_for_watchlist(db, watchlist_id)
    if event_ids:
        ids.update(row[0] for row in db.query(Claim.id).filter(Claim.event_id.in_(event_ids)).all())
    return {claim_id for claim_id in ids if (claim := db.get(Claim, claim_id)) and claim_lineage_allowed(claim)}


def source_ids_for_watchlist(db: Session, watchlist_id: UUID) -> set[UUID]:
    ids = {
        match.matched_object_id
        for match in _stored_or_fresh_matches(db, watchlist_id)
        if match.matched_object_type == WatchlistMatchedObjectType.source
    }
    for match in _stored_or_fresh_matches(db, watchlist_id):
        if match.matched_object_type == WatchlistMatchedObjectType.evidence:
            evidence = db.get(Evidence, match.matched_object_id)
            if evidence and evidence_lineage_allowed(evidence):
                ids.add(evidence.source_id)
    return ids


def matched_event_payloads(db: Session, watchlist_id: UUID) -> list[dict]:
    payloads = []
    for event_id in event_ids_for_watchlist(db, watchlist_id):
        event = db.get(Event, event_id)
        if event and event_lineage_allowed(event):
            payload = event_list_item(event, *events_service._event_counts(event))
            payload["matchReasons"] = reasons_for_object(db, watchlist_id, WatchlistMatchedObjectType.event, event.id)
            payloads.append(payload)
    return sorted(payloads, key=lambda item: (item["lastUpdatedAt"] is not None, item["lastUpdatedAt"]), reverse=True)


def matched_claim_payloads(db: Session, watchlist_id: UUID) -> list[dict]:
    claims = []
    for claim_id in claim_ids_for_watchlist(db, watchlist_id):
        claim = db.get(Claim, claim_id)
        if claim and claim_lineage_allowed(claim):
            payload = claim_item(claim)
            payload["matchReasons"] = reasons_for_object(db, watchlist_id, WatchlistMatchedObjectType.claim, claim.id)
            claims.append(payload)
    return sorted(claims, key=lambda item: item["confidenceScore"], reverse=True)


def reasons_for_object(db: Session, watchlist_id: UUID, object_type: WatchlistMatchedObjectType, object_id: UUID) -> list[str]:
    matches = (
        db.query(WatchlistMatch)
        .filter(
            WatchlistMatch.watchlist_id == watchlist_id,
            WatchlistMatch.matched_object_type == object_type,
            WatchlistMatch.matched_object_id == object_id,
        )
        .order_by(WatchlistMatch.match_score.desc())
        .all()
    )
    reasons = []
    for match in matches:
        reasons.extend(match.match_reasons)
    return list(dict.fromkeys(reasons))


def match_payload(match: WatchlistMatch) -> dict:
    return {
        "id": match.id,
        "watchlistItemId": match.watchlist_item_id,
        "targetType": match.target_type,
        "targetValue": match.target_value,
        "matchedObjectType": match.matched_object_type,
        "matchedObjectId": match.matched_object_id,
        "matchMode": match.match_mode,
        "matchScore": number(match.match_score),
        "matchReasons": match.match_reasons,
        "createdAt": match.created_at,
        "updatedAt": match.updated_at,
    }


def _matches_for_item(db: Session, item: WatchlistItem) -> list[dict]:
    if item.target_type == WatchlistTargetType.source:
        return _source_matches(db, item)
    matches = []
    if item.target_type in ENTITY_TARGETS:
        matches.extend(_entity_matches(db, item))
    matches.extend(_keyword_matches(db, item))
    return matches


def _entity_matches(db: Session, item: WatchlistItem) -> list[dict]:
    entities = _target_entities(db, item)
    matches = []
    for entity, mode, score, reason in entities:
        matches.append(_candidate(item, WatchlistMatchedObjectType.entity, entity.id, mode, score, [reason]))
        event_links = db.query(EventEntity).filter(EventEntity.entity_id == entity.id).all()
        for link in event_links:
            if link.event and event_lineage_allowed(link.event):
                matches.append(
                    _candidate(
                        item,
                        WatchlistMatchedObjectType.event,
                        link.event_id,
                        mode,
                        score,
                        [reason, f"Event is linked to entity {entity.name}."],
                    )
                )
        claim_links = db.query(ClaimEntity).filter(ClaimEntity.entity_id == entity.id).all()
        for link in claim_links:
            if link.claim and claim_lineage_allowed(link.claim):
                matches.append(
                    _candidate(
                        item,
                        WatchlistMatchedObjectType.claim,
                        link.claim_id,
                        mode,
                        score,
                        [reason, f"Claim is linked to entity {entity.name}."],
                    )
                )
    matches.extend(_graph_neighborhood_matches(db, item, {entity.id for entity, *_ in entities}))
    return matches


def _source_matches(db: Session, item: WatchlistItem) -> list[dict]:
    query = db.query(Source)
    if item.target_source_id or item.source_id:
        query = query.filter(Source.id == (item.target_source_id or item.source_id))
    else:
        query = query.filter(or_(Source.name.ilike(f"%{item.target_value}%"), Source.url.ilike(f"%{item.target_value}%")))
    matches = []
    for source in query.all():
        if source.name.startswith("[DEV SEED]"):
            continue
        matches.append(
            _candidate(
                item,
                WatchlistMatchedObjectType.source,
                source.id,
                WatchlistMatchMode.source,
                0.98,
                [f"Source matches watched target {source.name}."],
            )
        )
        for evidence in source.evidence_items:
            if not evidence_lineage_allowed(evidence):
                continue
            matches.append(
                _candidate(
                    item,
                    WatchlistMatchedObjectType.evidence,
                    evidence.id,
                    WatchlistMatchMode.source,
                    0.92,
                    [f"Evidence came from watched source {source.name}."],
                )
            )
            matches.append(
                _candidate(
                    item,
                    WatchlistMatchedObjectType.claim,
                    evidence.claim_id,
                    WatchlistMatchMode.source,
                    0.86,
                    [f"Claim has evidence from watched source {source.name}."],
                )
            )
            matches.append(
                _candidate(
                    item,
                    WatchlistMatchedObjectType.event,
                    evidence.claim.event_id,
                    WatchlistMatchMode.source,
                    0.8,
                    [f"Event has evidence from watched source {source.name}."],
                )
            )
        for raw in source.raw_items:
            if not raw_item_lineage_allowed(raw):
                continue
            for event_item in raw.event_items:
                if event_item.event and event_lineage_allowed(event_item.event):
                    matches.append(
                        _candidate(
                            item,
                            WatchlistMatchedObjectType.event,
                            event_item.event_id,
                            WatchlistMatchMode.source,
                            0.76,
                            [f"Event includes raw item from watched source {source.name}."],
                        )
                    )
    return matches


def _keyword_matches(db: Session, item: WatchlistItem) -> list[dict]:
    needle = item.target_value.strip().lower()
    if len(needle) < 3 or needle in BROAD_KEYWORDS:
        return []
    like = f"%{needle}%"
    matches = []
    for event in db.query(Event).filter(or_(Event.title.ilike(like), Event.summary.ilike(like), Event.category.ilike(like))).all():
        if not event_lineage_allowed(event):
            continue
        matches.append(
            _candidate(
                item,
                WatchlistMatchedObjectType.event,
                event.id,
                WatchlistMatchMode.topic_keyword,
                0.48,
                [f"Keyword appears in event text: {item.target_value}."],
            )
        )
    for claim in db.query(Claim).filter(Claim.text.ilike(like)).all():
        if not claim_lineage_allowed(claim):
            continue
        matches.append(
            _candidate(
                item,
                WatchlistMatchedObjectType.claim,
                claim.id,
                WatchlistMatchMode.topic_keyword,
                0.46,
                [f"Keyword appears in claim text: {item.target_value}."],
            )
        )
    return matches


def _graph_neighborhood_matches(db: Session, item: WatchlistItem, entity_ids: set[UUID]) -> list[dict]:
    if not entity_ids:
        return []
    event_ids = [
        row[0]
        for row in db.query(EventEntity.event_id).filter(EventEntity.entity_id.in_(entity_ids)).all()
        if (event := db.get(Event, row[0])) and event_lineage_allowed(event)
    ]
    if not event_ids:
        return []
    matches = []
    source_ids = {
        row[0]
        for row in db.query(Evidence.source_id).join(Claim, Claim.id == Evidence.claim_id).filter(Claim.event_id.in_(event_ids)).all()
    }
    if source_ids:
        related_claims = (
            db.query(Claim)
            .join(Evidence, Evidence.claim_id == Claim.id)
            .filter(Evidence.source_id.in_(source_ids), ~Claim.event_id.in_(event_ids))
            .all()
        )
        for claim in related_claims:
            if not claim_lineage_allowed(claim):
                continue
            matches.append(
                _candidate(
                    item,
                    WatchlistMatchedObjectType.claim,
                    claim.id,
                    WatchlistMatchMode.entity_graph,
                    0.42,
                    ["Graph neighborhood shares source context with watched entity events."],
                )
            )
            matches.append(
                _candidate(
                    item,
                    WatchlistMatchedObjectType.event,
                    claim.event_id,
                    WatchlistMatchMode.entity_graph,
                    0.4,
                    ["Graph neighborhood shares source context with watched entity events."],
                )
            )
    return matches


def _target_entities(db: Session, item: WatchlistItem) -> list[tuple[Entity, WatchlistMatchMode, float, str]]:
    if item.target_entity_id or item.entity_id:
        entity = db.get(Entity, item.target_entity_id or item.entity_id)
        return [(entity, WatchlistMatchMode.exact, 0.99, f"Target entity ID matches {entity.name}.")] if entity else []
    needle = item.target_value.strip().lower()
    entities = db.query(Entity).all()
    matches = []
    for entity in entities:
        if entity.name.lower() == needle:
            matches.append((entity, WatchlistMatchMode.exact, 0.96, f"Exact entity match: {entity.name}."))
        elif any(alias.lower() == needle for alias in (entity.aliases or [])):
            matches.append((entity, WatchlistMatchMode.alias, 0.9, f"Alias match for {entity.name}: {item.target_value}."))
    return matches


def _candidate(
    item: WatchlistItem,
    object_type: WatchlistMatchedObjectType,
    object_id: UUID,
    mode: WatchlistMatchMode,
    score: float,
    reasons: list[str],
) -> dict:
    return {
        "watchlistItemId": item.id,
        "targetType": item.target_type,
        "targetValue": item.target_value,
        "matchedObjectType": object_type,
        "matchedObjectId": object_id,
        "matchMode": mode,
        "matchScore": round(score, 3),
        "matchReasons": reasons,
    }


def _stored_or_fresh_matches(db: Session, watchlist_id: UUID) -> list[WatchlistMatch]:
    matches = db.query(WatchlistMatch).filter(WatchlistMatch.watchlist_id == watchlist_id).all()
    if matches:
        return matches
    recompute_matches(db, watchlist_id)
    return db.query(WatchlistMatch).filter(WatchlistMatch.watchlist_id == watchlist_id).all()
