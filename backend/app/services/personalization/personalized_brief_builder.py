from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy.orm import Session

from app.api.serializers import claim_item, event_list_item, source_brief
from app.models import Claim, Entity, Event, Source, WatchlistMatch, WatchlistPreference
from app.models.enums import ClaimStatus, ClaimType, EventStatus, WatchlistMatchedObjectType
from app.services import events_service
from app.services.data_origin_guard import query_without_dev_origins
from app.services.personalization.personalization_audit_logger import log_personalization_action
from app.services.personalization.personalization_schemas import PersonalizedBriefFilters
from app.services.personalization.personalized_ranking import rank_claim, rank_event
from app.services.personalization.watchlist_dispute_tracker import disputed_claims_for_watchlist
from app.services.personalization.watchlist_gap_tracker import evidence_gaps_for_watchlist
from app.services.personalization.watchlist_matcher import (
    claim_ids_for_watchlist,
    event_ids_for_watchlist,
    list_matches,
    reasons_for_object,
    source_ids_for_watchlist,
)
from app.services.personalization.watchlist_service import (
    preference_for_watchlist,
    preference_payload,
    preference_warnings,
    watchlist_or_404,
)

CONFIRMED_CLAIM_STATUSES = {ClaimStatus.confirmed, ClaimStatus.supported}
DISPUTED_CLAIM_STATUSES = {ClaimStatus.disputed, ClaimStatus.contradicted, ClaimStatus.false}


def build_personalized_brief(db: Session, filters: PersonalizedBriefFilters) -> dict:
    watchlist = watchlist_or_404(db, filters.watchlistId) if filters.watchlistId else None
    preference = preference_for_watchlist(db, watchlist) if watchlist else None
    if watchlist:
        list_matches(db, watchlist.id)
        db.refresh(watchlist)
    effective = _effective_filters(filters, preference)
    event_query = query_without_dev_origins(db.query(Event.id), Event)
    claim_query = query_without_dev_origins(db.query(Claim.id), Claim)
    event_ids = event_ids_for_watchlist(db, watchlist.id) if watchlist else {row[0] for row in event_query.all()}
    claim_ids = claim_ids_for_watchlist(db, watchlist.id) if watchlist else {row[0] for row in claim_query.all()}
    matches_by_event = _matches_by_object(db, watchlist.id, WatchlistMatchedObjectType.event) if watchlist else {}
    matches_by_claim = _matches_by_object(db, watchlist.id, WatchlistMatchedObjectType.claim) if watchlist else {}
    events = _filtered_events(db, event_ids, effective)
    claims = _filtered_claims(db, claim_ids, effective)

    confirmed_events = [_event_payload(db, event, watchlist.id if watchlist else None) for event in events if _is_confirmed_event(event)]
    confirmed_events.sort(
        key=lambda item: rank_event(db.get(Event, item["id"]), matches_by_event.get(item["id"], []), section="confirmed"), reverse=True
    )

    rising_signals = [_rising_payload(db, event, watchlist.id if watchlist else None) for event in events if _is_rising_signal(event)]
    rising_signals.sort(
        key=lambda item: rank_event(db.get(Event, item["id"]), matches_by_event.get(item["id"], []), section="rising"), reverse=True
    )

    disputed_claims = []
    if effective["includeDisputed"]:
        disputed_claims = (
            disputed_claims_for_watchlist(db, watchlist.id)
            if watchlist
            else [_claim_payload(db, claim, None, disputed=True) for claim in claims if claim.status in DISPUTED_CLAIM_STATUSES]
        )
        disputed_claims.sort(
            key=lambda item: rank_claim(db.get(Claim, item["id"]), matches_by_claim.get(item["id"], []), section="disputed"), reverse=True
        )

    developing_events = [
        _event_payload(db, event, watchlist.id if watchlist else None)
        for event in events
        if event.status in {EventStatus.developing, EventStatus.reported}
    ]
    developing_events.sort(
        key=lambda item: rank_event(db.get(Event, item["id"]), matches_by_event.get(item["id"], []), section="developing"), reverse=True
    )

    gaps = evidence_gaps_for_watchlist(db, watchlist.id) if watchlist and effective["includeEvidenceGaps"] else []
    entity_updates = _entity_updates(db, watchlist.id, events) if watchlist else []
    source_updates = _source_updates(db, watchlist.id) if watchlist else []

    limitations = _limitations(preference, effective, bool(watchlist), disputed_claims, gaps)
    ask_suggestions = _ask_suggestions(claims, gaps, disputed_claims, watchlist.id if watchlist else None)
    if watchlist:
        log_personalization_action(
            db,
            watchlist_id=watchlist.id,
            action="personalized_brief_generated",
            summary="Generated personalized evidence-backed brief.",
            metadata={"filters": effective},
        )
        db.commit()

    return {
        "watchlistId": watchlist.id if watchlist else None,
        "generatedAt": datetime.now(timezone.utc),
        "sections": {
            "confirmedEvents": confirmed_events[:20],
            "risingSignals": rising_signals[:20],
            "disputedClaims": disputed_claims[:20],
            "developingEvents": developing_events[:20],
            "evidenceGaps": gaps[:20],
            "entityUpdates": entity_updates[:20],
            "sourceUpdates": source_updates[:20],
            "askSuggestions": ask_suggestions[:8],
        },
        "limitations": limitations,
        "filtersApplied": effective,
    }


def _effective_filters(filters: PersonalizedBriefFilters, preference: WatchlistPreference | None) -> dict:
    return {
        "dateFrom": filters.dateFrom,
        "dateTo": filters.dateTo,
        "minConfidence": filters.minConfidence
        if filters.minConfidence is not None
        else (float(preference.min_confidence) if preference and preference.min_confidence is not None else None),
        "minSignal": filters.minSignal
        if filters.minSignal is not None
        else (float(preference.min_signal) if preference and preference.min_signal is not None else None),
        "includeCommunitySignals": filters.includeCommunitySignals
        if filters.includeCommunitySignals is not None
        else (preference.include_community_signals if preference else True),
        "includeDisputed": filters.includeDisputed
        if filters.includeDisputed is not None
        else (preference.include_disputed_claims if preference else True),
        "includeEvidenceGaps": filters.includeEvidenceGaps
        if filters.includeEvidenceGaps is not None
        else (preference.include_evidence_gaps if preference else True),
        "sourceTypes": [item.value for item in filters.sourceTypes],
        "categories": filters.categories,
        "preferenceWarnings": preference_warnings(preference) if preference else ["Personalization changes ranking, not evidence status."],
        "preference": preference_payload(preference) if preference else None,
    }


def _filtered_events(db: Session, event_ids: set[UUID], filters: dict) -> list[Event]:
    if not event_ids:
        return []
    query = db.query(Event).filter(Event.id.in_(event_ids))
    query = query_without_dev_origins(query, Event)
    if filters["dateFrom"] is not None:
        query = query.filter(Event.last_updated_at >= filters["dateFrom"])
    if filters["dateTo"] is not None:
        query = query.filter(Event.last_updated_at <= filters["dateTo"])
    if filters["minConfidence"] is not None:
        query = query.filter(Event.confidence_score >= filters["minConfidence"])
    if filters["minSignal"] is not None:
        query = query.filter(Event.signal_score >= filters["minSignal"])
    if filters["categories"]:
        query = query.filter(Event.category.in_(filters["categories"]))
    return query.all()


def _filtered_claims(db: Session, claim_ids: set[UUID], filters: dict) -> list[Claim]:
    if not claim_ids:
        return []
    query = db.query(Claim).filter(Claim.id.in_(claim_ids))
    query = query_without_dev_origins(query, Claim)
    if filters["minConfidence"] is not None:
        query = query.filter(Claim.confidence_score >= filters["minConfidence"])
    if not filters["includeCommunitySignals"]:
        query = query.filter(Claim.claim_type != ClaimType.community_signal)
    if not filters["includeDisputed"]:
        query = query.filter(~Claim.status.in_(DISPUTED_CLAIM_STATUSES))
    return query.all()


def _event_payload(db: Session, event: Event, watchlist_id: UUID | None) -> dict:
    payload = event_list_item(event, *events_service._event_counts(event))
    payload["matchReasons"] = reasons_for_object(db, watchlist_id, WatchlistMatchedObjectType.event, event.id) if watchlist_id else []
    payload["evidenceStatusNote"] = "Personalization changes ranking, not evidence status."
    return payload


def _rising_payload(db: Session, event: Event, watchlist_id: UUID | None) -> dict:
    payload = _event_payload(db, event, watchlist_id)
    payload["warning"] = "High signal does not mean confirmed."
    return payload


def _claim_payload(db: Session, claim: Claim, watchlist_id: UUID | None, *, disputed: bool = False) -> dict:
    payload = claim_item(claim)
    payload["matchReasons"] = reasons_for_object(db, watchlist_id, WatchlistMatchedObjectType.claim, claim.id) if watchlist_id else []
    if disputed:
        payload["warning"] = "Following this entity does not resolve the dispute or upgrade confidence."
    return payload


def _is_confirmed_event(event: Event) -> bool:
    if event.status not in {EventStatus.confirmed, EventStatus.resolved}:
        return False
    return any(claim.status in CONFIRMED_CLAIM_STATUSES and claim.claim_type != ClaimType.community_signal for claim in event.claims)


def _is_rising_signal(event: Event) -> bool:
    return float(event.signal_score or 0) >= 60 and event.status not in {EventStatus.confirmed, EventStatus.resolved}


def _entity_updates(db: Session, watchlist_id: UUID, events: list[Event]) -> list[dict]:
    event_ids = {event.id for event in events}
    updates = []
    seen = set()
    for match in (
        db.query(WatchlistMatch)
        .filter(WatchlistMatch.watchlist_id == watchlist_id, WatchlistMatch.matched_object_type == WatchlistMatchedObjectType.entity)
        .all()
    ):
        entity = db.get(Entity, match.matched_object_id)
        if not entity or entity.id in seen:
            continue
        involved = [link.event_id for link in entity.event_entities if link.event_id in event_ids]
        updates.append(
            {
                "entity": {"id": entity.id, "name": entity.name, "entityType": entity.entity_type},
                "eventIds": involved,
                "matchReasons": match.match_reasons,
            }
        )
        seen.add(entity.id)
    return updates


def _source_updates(db: Session, watchlist_id: UUID) -> list[dict]:
    updates = []
    for source_id in source_ids_for_watchlist(db, watchlist_id):
        source = db.get(Source, source_id)
        if source:
            updates.append({"source": source_brief(source), "sourceLimitations": _source_limitations(source)})
    return updates


def _source_limitations(source: Source) -> list[str]:
    limitations = []
    if source.registry is None:
        limitations.append(f"{source.name} has no source registry policy.")
    elif not source.registry.can_confirm_facts:
        limitations.append(f"{source.name} cannot confirm facts under source policy.")
    elif source.registry.requires_corroboration:
        limitations.append(f"{source.name} requires corroboration.")
    return limitations


def _matches_by_object(db: Session, watchlist_id: UUID, object_type: WatchlistMatchedObjectType) -> dict[UUID, list[WatchlistMatch]]:
    output: dict[UUID, list[WatchlistMatch]] = {}
    for match in (
        db.query(WatchlistMatch)
        .filter(WatchlistMatch.watchlist_id == watchlist_id, WatchlistMatch.matched_object_type == object_type)
        .all()
    ):
        output.setdefault(match.matched_object_id, []).append(match)
    return output


def _ask_suggestions(claims: list[Claim], gaps: list[dict], disputed_claims: list[dict], watchlist_id: UUID | None) -> list[dict]:
    suggestions = []
    for gap in gaps[:3]:
        suggestions.append(
            {
                "question": f"What evidence is missing for this claim: {gap['description']}?",
                "claimId": gap["claimId"],
                "watchlistId": watchlist_id,
            }
        )
    for claim in claims[:3]:
        suggestions.append(
            {"question": f"What evidence supports or limits this claim: {claim.text}", "claimId": claim.id, "watchlistId": watchlist_id}
        )
    for claim in disputed_claims[:2]:
        suggestions.append(
            {
                "question": f"What contradictions are documented for this claim: {claim['text']}",
                "claimId": claim["id"],
                "watchlistId": watchlist_id,
            }
        )
    return suggestions


def _limitations(
    preference: WatchlistPreference | None, filters: dict, has_watchlist: bool, disputed_claims: list[dict], gaps: list[dict]
) -> list[str]:
    limitations = list(filters["preferenceWarnings"])
    if not has_watchlist:
        limitations.append("No watchlist filter was applied; brief uses all stored records.")
    if not filters["includeDisputed"]:
        limitations.append("Disputed claims were explicitly filtered from the brief; their evidence status remains unchanged.")
    elif not disputed_claims:
        limitations.append("No matched disputed claims were found in stored records.")
    if not filters["includeEvidenceGaps"]:
        limitations.append("Evidence gaps were explicitly filtered from the brief; uncertainty remains.")
    elif not gaps:
        limitations.append("No open matched EvidenceGaps were found in stored records.")
    limitations.append("Ask suggestions are generated only from stored matched claims, disputes, or EvidenceGaps.")
    return list(dict.fromkeys(limitations))
