from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.api.errors import api_error
from app.api.schemas import (
    EventClaimsResponse,
    EventDetailResponse,
    EventEvidenceResponse,
    EventLifecycleResponse,
    EventsListResponse,
    EventTimelineResponse,
    RelatedEventsResponse,
    ScoreExplanationResponse,
    ScoreResponse,
)
from app.api.serializers import score_payload
from app.models.enums import ClaimStatus, ClaimType, EventStatus, SourceType
from app.services import events_service
from app.services.scoring.score_explainer import latest_explanation
from app.services.timeline.lifecycle_status_calculator import calculate_lifecycle_status

router = APIRouter(prefix="/events", tags=["events"])


@router.get("", response_model=EventsListResponse)
def list_events(
    category: str | None = None,
    status: EventStatus | None = None,
    minConfidence: float | None = Query(default=None, ge=0, le=100),
    minSignal: float | None = Query(default=None, ge=0, le=100),
    sourceType: SourceType | None = None,
    entity: str | None = None,
    dateFrom: datetime | None = None,
    dateTo: datetime | None = None,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> dict:
    return events_service.list_events(
        db,
        category=category,
        status=status,
        min_confidence=minConfidence,
        min_signal=minSignal,
        source_type=sourceType,
        entity=entity,
        date_from=dateFrom,
        date_to=dateTo,
        limit=limit,
        offset=offset,
    )


@router.get("/{event_id}", response_model=EventDetailResponse)
def get_event(event_id: UUID, db: Session = Depends(get_db)) -> dict:
    return events_service.get_event_detail(db, event_id)


@router.get("/{event_id}/claims", response_model=EventClaimsResponse)
def get_event_claims(
    event_id: UUID,
    claimType: ClaimType | None = None,
    status: ClaimStatus | None = None,
    minConfidence: float | None = Query(default=None, ge=0, le=100),
    db: Session = Depends(get_db),
) -> dict:
    return events_service.list_event_claims(db, event_id, claim_type=claimType, status=status, min_confidence=minConfidence)


@router.get("/{event_id}/evidence", response_model=EventEvidenceResponse)
def get_event_evidence(event_id: UUID, db: Session = Depends(get_db)) -> dict:
    return events_service.list_event_evidence(db, event_id)


@router.get("/{event_id}/timeline", response_model=EventTimelineResponse)
def get_event_timeline(event_id: UUID, db: Session = Depends(get_db)) -> dict:
    return events_service.list_event_timeline(db, event_id)


@router.get("/{event_id}/related", response_model=RelatedEventsResponse)
def get_related_events(event_id: UUID, limit: int = Query(default=20, ge=1, le=100), db: Session = Depends(get_db)) -> dict:
    return events_service.list_related_events(db, event_id, limit=limit)


@router.get("/{event_id}/lifecycle", response_model=EventLifecycleResponse)
def get_event_lifecycle(event_id: UUID, db: Session = Depends(get_db)) -> dict:
    event = events_service._event_or_404(db, event_id)
    result = calculate_lifecycle_status(event)
    return {"eventId": event_id, "status": result.status, "reasons": result.reasons, "limitations": result.limitations}


@router.get("/{event_id}/score", response_model=ScoreResponse)
def get_event_score(event_id: UUID, db: Session = Depends(get_db)) -> dict:
    events_service._event_or_404(db, event_id)
    explanation = latest_explanation(db, target_type="event", target_id=event_id)
    if explanation is None:
        raise api_error(
            404, "SCORE_NOT_FOUND", "No stored score exists for this event. Recompute scoring first.", {"eventId": str(event_id)}
        )
    return {"score": score_payload(explanation)}


@router.get("/{event_id}/score-explanation", response_model=ScoreExplanationResponse)
def get_event_score_explanation(event_id: UUID, db: Session = Depends(get_db)) -> dict:
    events_service._event_or_404(db, event_id)
    explanation = latest_explanation(db, target_type="event", target_id=event_id)
    if explanation is None:
        raise api_error(
            404, "SCORE_EXPLANATION_NOT_FOUND", "No stored score explanation exists for this event.", {"eventId": str(event_id)}
        )
    return {"scoreExplanation": score_payload(explanation)}
