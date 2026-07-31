from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.api.errors import api_error
from app.api.schemas import (
    ClusteringRunListResponse,
    ClusteringRunResponse,
    EventCandidateApproveResponse,
    EventCandidateGenerateRequest,
    EventCandidateGenerateResponse,
    EventCandidateListResponse,
    EventCandidateMergeRequest,
    EventCandidateRejectRequest,
    EventCandidateResponse,
)
from app.api.serializers import clustering_run_item, event_candidate_item_payload
from app.models import ClusteringRun, EventCandidate, EventCandidateReviewStatus
from app.services import events_service
from app.services.clustering import event_candidate_generator

router = APIRouter(prefix="/admin", tags=["admin-clustering"])


@router.post("/event-candidates/generate", response_model=EventCandidateGenerateResponse)
def generate_event_candidates(payload: EventCandidateGenerateRequest | None = None, db: Session = Depends(get_db)) -> dict:
    run = event_candidate_generator.run_clustering(db, limit=payload.limit if payload else 200)
    return {"clusteringRun": clustering_run_item(run)}


@router.get("/event-candidates", response_model=EventCandidateListResponse)
def list_event_candidates(
    reviewStatus: EventCandidateReviewStatus | None = None,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> dict:
    query = db.query(EventCandidate)
    if reviewStatus:
        query = query.filter(EventCandidate.review_status == reviewStatus)
    total = query.count()
    candidates = query.order_by(EventCandidate.created_at.desc()).offset(offset).limit(limit).all()
    return {
        "items": [event_candidate_item_payload(candidate, include_items=False) for candidate in candidates],
        "limit": limit,
        "offset": offset,
        "total": total,
    }


@router.get("/event-candidates/{candidate_id}", response_model=EventCandidateResponse)
def get_event_candidate(candidate_id: UUID, db: Session = Depends(get_db)) -> dict:
    candidate = event_candidate_generator.candidate_or_404(db, candidate_id)
    return {"eventCandidate": event_candidate_item_payload(candidate)}


@router.post("/event-candidates/{candidate_id}/approve", response_model=EventCandidateApproveResponse)
def approve_event_candidate(candidate_id: UUID, db: Session = Depends(get_db)) -> dict:
    event = event_candidate_generator.approve_candidate(db, candidate_id)
    return {"event": events_service.get_event_detail(db, event.id)}


@router.post("/event-candidates/{candidate_id}/reject", response_model=EventCandidateResponse)
def reject_event_candidate(candidate_id: UUID, payload: EventCandidateRejectRequest | None = None, db: Session = Depends(get_db)) -> dict:
    candidate = event_candidate_generator.reject_candidate(db, candidate_id)
    if payload and payload.reason:
        metadata = dict(candidate.candidate_metadata or {})
        metadata["rejectionReason"] = payload.reason
        candidate.candidate_metadata = metadata
        db.commit()
        db.refresh(candidate)
    return {"eventCandidate": event_candidate_item_payload(candidate)}


@router.post("/event-candidates/{candidate_id}/merge-into-event", response_model=EventCandidateApproveResponse)
def merge_event_candidate(candidate_id: UUID, payload: EventCandidateMergeRequest, db: Session = Depends(get_db)) -> dict:
    event = event_candidate_generator.merge_candidate_into_event(db, candidate_id, payload.eventId)
    return {"event": events_service.get_event_detail(db, event.id)}


@router.post("/clustering/run", response_model=ClusteringRunResponse)
def run_clustering(payload: EventCandidateGenerateRequest | None = None, db: Session = Depends(get_db)) -> dict:
    run = event_candidate_generator.run_clustering(db, limit=payload.limit if payload else 200)
    return {"clusteringRun": clustering_run_item(run)}


@router.get("/clustering/runs", response_model=ClusteringRunListResponse)
def list_clustering_runs(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> dict:
    query = db.query(ClusteringRun)
    total = query.count()
    runs = query.order_by(ClusteringRun.created_at.desc()).offset(offset).limit(limit).all()
    return {"items": [clustering_run_item(run) for run in runs], "limit": limit, "offset": offset, "total": total}


@router.get("/clustering/runs/{run_id}", response_model=ClusteringRunResponse)
def get_clustering_run(run_id: UUID, db: Session = Depends(get_db)) -> dict:
    run = db.get(ClusteringRun, run_id)
    if run is None:
        raise api_error(404, "CLUSTERING_RUN_NOT_FOUND", "Clustering run was not found.", {"clusteringRunId": str(run_id)})
    return {"clusteringRun": clustering_run_item(run)}
