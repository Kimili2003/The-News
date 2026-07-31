from uuid import UUID

from sqlalchemy.orm import Session

from app.api.errors import api_error
from app.models import Entity, PersonalizationAuditLog, Source, Watchlist, WatchlistItem, WatchlistPreference
from app.models.enums import WatchlistTargetType
from app.services.personalization.personalization_audit_logger import log_personalization_action
from app.services.personalization.personalization_schemas import (
    DEV_USER_ID,
    WatchlistCreateRequest,
    WatchlistItemCreateRequest,
    WatchlistItemPatchRequest,
    WatchlistPatchRequest,
    WatchlistPreferencePatchRequest,
)


def watchlist_or_404(db: Session, watchlist_id: UUID) -> Watchlist:
    watchlist = db.get(Watchlist, watchlist_id)
    if watchlist is None:
        raise api_error(404, "WATCHLIST_NOT_FOUND", "Watchlist was not found.", {"watchlistId": str(watchlist_id)})
    return watchlist


def item_or_404(db: Session, watchlist: Watchlist, item_id: UUID) -> WatchlistItem:
    item = db.get(WatchlistItem, item_id)
    if item is None or item.watchlist_id != watchlist.id:
        raise api_error(404, "WATCHLIST_ITEM_NOT_FOUND", "Watchlist item was not found.", {"watchlistItemId": str(item_id)})
    return item


def preference_for_watchlist(db: Session, watchlist: Watchlist) -> WatchlistPreference:
    if watchlist.preferences is not None:
        return watchlist.preferences
    preference = WatchlistPreference(
        watchlist_id=watchlist.id,
        include_community_signals=True,
        include_disputed_claims=True,
        include_evidence_gaps=True,
    )
    db.add(preference)
    db.flush()
    return preference


def list_watchlists(db: Session, *, user_id: UUID | None = None) -> dict:
    query = db.query(Watchlist)
    if user_id:
        query = query.filter(Watchlist.user_id == user_id)
    items = query.order_by(Watchlist.updated_at.desc(), Watchlist.created_at.desc()).all()
    return {"items": [watchlist_payload(item) for item in items], "total": len(items)}


def create_watchlist(db: Session, payload: WatchlistCreateRequest) -> dict:
    watchlist = Watchlist(user_id=payload.userId or DEV_USER_ID, name=payload.name.strip(), description=payload.description)
    db.add(watchlist)
    db.flush()
    preference_for_watchlist(db, watchlist)
    log_personalization_action(db, watchlist_id=watchlist.id, action="watchlist_created", summary=f"Created watchlist {watchlist.name}.")
    db.commit()
    db.refresh(watchlist)
    return {"watchlist": watchlist_payload(watchlist)}


def update_watchlist(db: Session, watchlist_id: UUID, payload: WatchlistPatchRequest) -> dict:
    watchlist = watchlist_or_404(db, watchlist_id)
    if payload.name is not None:
        watchlist.name = payload.name.strip()
    if "description" in payload.model_fields_set:
        watchlist.description = payload.description
    log_personalization_action(db, watchlist_id=watchlist.id, action="watchlist_updated", summary=f"Updated watchlist {watchlist.name}.")
    db.commit()
    db.refresh(watchlist)
    return {"watchlist": watchlist_payload(watchlist)}


def delete_watchlist(db: Session, watchlist_id: UUID) -> dict:
    watchlist = watchlist_or_404(db, watchlist_id)
    payload = watchlist_payload(watchlist)
    db.query(PersonalizationAuditLog).filter(PersonalizationAuditLog.watchlist_id == watchlist.id).update({"watchlist_id": None})
    db.delete(watchlist)
    db.commit()
    return {"watchlist": payload}


def list_items(db: Session, watchlist_id: UUID) -> dict:
    watchlist = watchlist_or_404(db, watchlist_id)
    items = sorted(watchlist.items, key=lambda item: item.created_at)
    return {"watchlistId": watchlist.id, "items": [watchlist_item_payload(item) for item in items]}


def add_item(db: Session, watchlist_id: UUID, payload: WatchlistItemCreateRequest) -> dict:
    watchlist = watchlist_or_404(db, watchlist_id)
    target_entity_id, target_source_id = _validate_target_refs(db, payload.targetType, payload.targetEntityId, payload.targetSourceId)
    item = WatchlistItem(
        watchlist_id=watchlist.id,
        target_type=payload.targetType,
        target_value=payload.targetValue,
        match_mode=payload.matchMode,
        target_entity_id=target_entity_id,
        entity_id=target_entity_id,
        target_source_id=target_source_id,
        source_id=target_source_id,
    )
    db.add(item)
    db.flush()
    log_personalization_action(db, watchlist_id=watchlist.id, action="watchlist_item_added", summary=f"Added {item.target_value}.")
    db.commit()
    db.refresh(item)
    return {"item": watchlist_item_payload(item)}


def update_item(db: Session, watchlist_id: UUID, item_id: UUID, payload: WatchlistItemPatchRequest) -> dict:
    watchlist = watchlist_or_404(db, watchlist_id)
    item = item_or_404(db, watchlist, item_id)
    target_type = payload.targetType or item.target_type
    target_entity_id = payload.targetEntityId if "targetEntityId" in payload.model_fields_set else item.target_entity_id
    target_source_id = payload.targetSourceId if "targetSourceId" in payload.model_fields_set else item.target_source_id
    target_entity_id, target_source_id = _validate_target_refs(db, target_type, target_entity_id, target_source_id)
    item.target_type = target_type
    if payload.targetValue is not None:
        item.target_value = payload.targetValue
    if payload.matchMode is not None:
        item.match_mode = payload.matchMode
    item.target_entity_id = target_entity_id
    item.entity_id = target_entity_id
    item.target_source_id = target_source_id
    item.source_id = target_source_id
    log_personalization_action(db, watchlist_id=watchlist.id, action="watchlist_item_updated", summary=f"Updated {item.target_value}.")
    db.commit()
    db.refresh(item)
    return {"item": watchlist_item_payload(item)}


def delete_item(db: Session, watchlist_id: UUID, item_id: UUID) -> dict:
    watchlist = watchlist_or_404(db, watchlist_id)
    item = item_or_404(db, watchlist, item_id)
    payload = watchlist_item_payload(item)
    db.delete(item)
    log_personalization_action(db, watchlist_id=watchlist.id, action="watchlist_item_deleted", summary=f"Deleted {item.target_value}.")
    db.commit()
    return {"item": payload}


def get_preferences(db: Session, watchlist_id: UUID) -> dict:
    watchlist = watchlist_or_404(db, watchlist_id)
    preference = preference_for_watchlist(db, watchlist)
    db.commit()
    db.refresh(preference)
    return {"preferences": preference_payload(preference), "warnings": preference_warnings(preference)}


def update_preferences(db: Session, watchlist_id: UUID, payload: WatchlistPreferencePatchRequest) -> dict:
    watchlist = watchlist_or_404(db, watchlist_id)
    preference = preference_for_watchlist(db, watchlist)
    if "minConfidence" in payload.model_fields_set:
        preference.min_confidence = payload.minConfidence
    if "minSignal" in payload.model_fields_set:
        preference.min_signal = payload.minSignal
    if payload.includeCommunitySignals is not None:
        preference.include_community_signals = payload.includeCommunitySignals
    if payload.includeDisputedClaims is not None:
        preference.include_disputed_claims = payload.includeDisputedClaims
    if payload.includeEvidenceGaps is not None:
        preference.include_evidence_gaps = payload.includeEvidenceGaps
    if payload.preferredSourceTypes is not None:
        preference.preferred_source_types = [item.value for item in payload.preferredSourceTypes]
    if payload.mutedSourceTypes is not None:
        preference.muted_source_types = [item.value for item in payload.mutedSourceTypes]
    log_personalization_action(
        db, watchlist_id=watchlist.id, action="watchlist_preferences_updated", summary="Updated watchlist preferences."
    )
    db.commit()
    db.refresh(preference)
    return {"preferences": preference_payload(preference), "warnings": preference_warnings(preference)}


def watchlist_payload(watchlist: Watchlist) -> dict:
    return {
        "id": watchlist.id,
        "userId": watchlist.user_id,
        "name": watchlist.name,
        "description": watchlist.description,
        "createdAt": watchlist.created_at,
        "updatedAt": watchlist.updated_at,
        "itemCount": len(watchlist.items),
    }


def watchlist_item_payload(item: WatchlistItem) -> dict:
    return {
        "id": item.id,
        "watchlistId": item.watchlist_id,
        "targetType": item.target_type,
        "targetValue": item.target_value,
        "matchMode": item.match_mode,
        "targetEntityId": item.target_entity_id or item.entity_id,
        "targetSourceId": item.target_source_id or item.source_id,
        "createdAt": item.created_at,
        "updatedAt": item.updated_at,
    }


def preference_payload(preference: WatchlistPreference) -> dict:
    return {
        "id": preference.id,
        "watchlistId": preference.watchlist_id,
        "minConfidence": float(preference.min_confidence) if preference.min_confidence is not None else None,
        "minSignal": float(preference.min_signal) if preference.min_signal is not None else None,
        "includeCommunitySignals": preference.include_community_signals,
        "includeDisputedClaims": preference.include_disputed_claims,
        "includeEvidenceGaps": preference.include_evidence_gaps,
        "preferredSourceTypes": preference.preferred_source_types or [],
        "mutedSourceTypes": preference.muted_source_types or [],
        "createdAt": preference.created_at,
        "updatedAt": preference.updated_at,
    }


def preference_warnings(preference: WatchlistPreference) -> list[str]:
    warnings = ["Personalization changes ranking, not evidence status."]
    if not preference.include_disputed_claims:
        warnings.append("Disputed claims are explicitly muted for this watchlist view; their evidence status is unchanged.")
    if not preference.include_evidence_gaps:
        warnings.append("Evidence gaps are explicitly muted for this watchlist view; uncertainty is not resolved.")
    if not preference.include_community_signals:
        warnings.append("Community signals are muted; signal visibility may be reduced, but facts are unchanged.")
    return warnings


def _validate_target_refs(
    db: Session, target_type: WatchlistTargetType, entity_id: UUID | None, source_id: UUID | None
) -> tuple[UUID | None, UUID | None]:
    if entity_id is not None and db.get(Entity, entity_id) is None:
        raise api_error(404, "ENTITY_NOT_FOUND", "Target entity was not found.", {"entityId": str(entity_id)})
    if source_id is not None and db.get(Source, source_id) is None:
        raise api_error(404, "SOURCE_NOT_FOUND", "Target source was not found.", {"sourceId": str(source_id)})
    if target_type == WatchlistTargetType.source and source_id is not None:
        return entity_id, source_id
    if target_type != WatchlistTargetType.source and source_id is not None:
        raise api_error(
            400, "INVALID_WATCHLIST_TARGET", "Only source watchlist items may use targetSourceId.", {"targetType": target_type.value}
        )
    return entity_id, source_id
