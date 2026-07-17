from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.models.enums import SourceType
from app.services.personalization import watchlist_service
from app.services.personalization.personalization_schemas import (
    PersonalizedBriefFilters,
    WatchlistCreateRequest,
    WatchlistItemCreateRequest,
    WatchlistItemPatchRequest,
    WatchlistPatchRequest,
    WatchlistPreferencePatchRequest,
)
from app.services.personalization.personalized_brief_builder import build_personalized_brief
from app.services.personalization.watchlist_dispute_tracker import list_watchlist_disputed_claims
from app.services.personalization.watchlist_gap_tracker import list_watchlist_evidence_gaps
from app.services.personalization.watchlist_matcher import list_matches, matched_claim_payloads, matched_event_payloads, recompute_matches
from app.services.personalization.watchlist_signal_tracker import list_watchlist_signals

router = APIRouter(prefix="/watchlists", tags=["watchlists"])
personalized_router = APIRouter(prefix="/personalized", tags=["personalized"])


@router.get("")
def get_watchlists(userId: UUID | None = None, db: Session = Depends(get_db)) -> dict:
    return watchlist_service.list_watchlists(db, user_id=userId)


@router.post("", status_code=status.HTTP_201_CREATED)
def post_watchlist(payload: WatchlistCreateRequest, db: Session = Depends(get_db)) -> dict:
    return watchlist_service.create_watchlist(db, payload)


@router.get("/{watchlist_id}")
def get_watchlist_route(watchlist_id: UUID, db: Session = Depends(get_db)) -> dict:
    return {"watchlist": watchlist_service.watchlist_payload(watchlist_service.watchlist_or_404(db, watchlist_id))}


@router.patch("/{watchlist_id}")
def patch_watchlist(watchlist_id: UUID, payload: WatchlistPatchRequest, db: Session = Depends(get_db)) -> dict:
    return watchlist_service.update_watchlist(db, watchlist_id, payload)


@router.delete("/{watchlist_id}")
def delete_watchlist_route(watchlist_id: UUID, db: Session = Depends(get_db)) -> dict:
    return watchlist_service.delete_watchlist(db, watchlist_id)


@router.get("/{watchlist_id}/items")
def get_watchlist_items(watchlist_id: UUID, db: Session = Depends(get_db)) -> dict:
    return watchlist_service.list_items(db, watchlist_id)


@router.post("/{watchlist_id}/items", status_code=status.HTTP_201_CREATED)
def post_watchlist_item(watchlist_id: UUID, payload: WatchlistItemCreateRequest, db: Session = Depends(get_db)) -> dict:
    return watchlist_service.add_item(db, watchlist_id, payload)


@router.patch("/{watchlist_id}/items/{item_id}")
def patch_watchlist_item(watchlist_id: UUID, item_id: UUID, payload: WatchlistItemPatchRequest, db: Session = Depends(get_db)) -> dict:
    return watchlist_service.update_item(db, watchlist_id, item_id, payload)


@router.delete("/{watchlist_id}/items/{item_id}")
def delete_watchlist_item(watchlist_id: UUID, item_id: UUID, db: Session = Depends(get_db)) -> dict:
    return watchlist_service.delete_item(db, watchlist_id, item_id)


@router.get("/{watchlist_id}/preferences")
def get_watchlist_preferences(watchlist_id: UUID, db: Session = Depends(get_db)) -> dict:
    return watchlist_service.get_preferences(db, watchlist_id)


@router.patch("/{watchlist_id}/preferences")
def patch_watchlist_preferences(watchlist_id: UUID, payload: WatchlistPreferencePatchRequest, db: Session = Depends(get_db)) -> dict:
    return watchlist_service.update_preferences(db, watchlist_id, payload)


@router.get("/{watchlist_id}/matches")
def get_watchlist_matches(watchlist_id: UUID, db: Session = Depends(get_db)) -> dict:
    return list_matches(db, watchlist_id)


@router.post("/{watchlist_id}/recompute-matches")
def post_recompute_matches(watchlist_id: UUID, db: Session = Depends(get_db)) -> dict:
    return recompute_matches(db, watchlist_id)


@router.get("/{watchlist_id}/events")
def get_watchlist_events(watchlist_id: UUID, db: Session = Depends(get_db)) -> dict:
    return {"watchlistId": watchlist_id, "items": matched_event_payloads(db, watchlist_id)}


@router.get("/{watchlist_id}/claims")
def get_watchlist_claims(watchlist_id: UUID, db: Session = Depends(get_db)) -> dict:
    return {"watchlistId": watchlist_id, "items": matched_claim_payloads(db, watchlist_id)}


@router.get("/{watchlist_id}/signals")
def get_watchlist_signals(watchlist_id: UUID, db: Session = Depends(get_db)) -> dict:
    return list_watchlist_signals(db, watchlist_id)


@router.get("/{watchlist_id}/evidence-gaps")
def get_watchlist_gaps(watchlist_id: UUID, db: Session = Depends(get_db)) -> dict:
    return list_watchlist_evidence_gaps(db, watchlist_id)


@router.get("/{watchlist_id}/disputed-claims")
def get_watchlist_disputed(watchlist_id: UUID, db: Session = Depends(get_db)) -> dict:
    return list_watchlist_disputed_claims(db, watchlist_id)


@personalized_router.get("/brief")
def get_personalized_brief(
    watchlistId: UUID | None = None,
    dateFrom: datetime | None = None,
    dateTo: datetime | None = None,
    minConfidence: float | None = Query(default=None, ge=0, le=100),
    minSignal: float | None = Query(default=None, ge=0, le=100),
    includeCommunitySignals: bool | None = None,
    includeDisputed: bool | None = None,
    includeEvidenceGaps: bool | None = None,
    sourceTypes: list[SourceType] = Query(default=[]),
    categories: list[str] = Query(default=[]),
    db: Session = Depends(get_db),
) -> dict:
    return build_personalized_brief(
        db,
        PersonalizedBriefFilters(
            watchlistId=watchlistId,
            dateFrom=dateFrom,
            dateTo=dateTo,
            minConfidence=minConfidence,
            minSignal=minSignal,
            includeCommunitySignals=includeCommunitySignals,
            includeDisputed=includeDisputed,
            includeEvidenceGaps=includeEvidenceGaps,
            sourceTypes=sourceTypes,
            categories=categories,
        ),
    )
