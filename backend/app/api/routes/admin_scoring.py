from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.api.schemas import (
    ClaimsWithOpenEvidenceGapsResponse,
    DisputedClaimsResponse,
    LowConfidenceHighSignalResponse,
    ScoringRunListResponse,
    ScoringRunResponse,
)
from app.api.serializers import claim_item, score_payload, scoring_run_item
from app.models import Claim, EvidenceGap, EvidenceGapStatus, ScoreExplanation, ScoringRun
from app.models.enums import ClaimStatus
from app.services.scoring import scoring_runner

router = APIRouter(prefix="/admin", tags=["admin-scoring"])


@router.post("/scoring/claims/{claim_id}/recompute", response_model=ScoringRunResponse)
def recompute_claim_score(claim_id: UUID, db: Session = Depends(get_db)) -> dict:
    run = scoring_runner.recompute_claim(db, claim_id)
    return {"scoringRun": scoring_run_item(run)}


@router.post("/scoring/events/{event_id}/recompute", response_model=ScoringRunResponse)
def recompute_event_score(event_id: UUID, db: Session = Depends(get_db)) -> dict:
    run = scoring_runner.recompute_event(db, event_id)
    return {"scoringRun": scoring_run_item(run)}


@router.post("/scoring/recompute-all", response_model=ScoringRunResponse)
def recompute_all_scores(db: Session = Depends(get_db)) -> dict:
    run = scoring_runner.recompute_all(db)
    return {"scoringRun": scoring_run_item(run)}


@router.get("/scoring-runs", response_model=ScoringRunListResponse)
def list_scoring_runs(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> dict:
    query = db.query(ScoringRun)
    total = query.count()
    runs = query.order_by(ScoringRun.created_at.desc()).offset(offset).limit(limit).all()
    return {"items": [scoring_run_item(run) for run in runs], "limit": limit, "offset": offset, "total": total}


@router.get("/scoring-runs/{run_id}", response_model=ScoringRunResponse)
def get_scoring_run(run_id: UUID, db: Session = Depends(get_db)) -> dict:
    run = db.get(ScoringRun, run_id)
    if run is None:
        from app.api.errors import api_error

        raise api_error(404, "SCORING_RUN_NOT_FOUND", "Scoring run was not found.", {"scoringRunId": str(run_id)})
    return {"scoringRun": scoring_run_item(run)}


@router.get("/low-confidence-high-signal", response_model=LowConfidenceHighSignalResponse)
def low_confidence_high_signal(db: Session = Depends(get_db)) -> dict:
    explanations = (
        db.query(ScoreExplanation)
        .filter(
            ScoreExplanation.target_type == "claim",
            ScoreExplanation.confidence_score < 45,
            ScoreExplanation.signal_score >= 65,
        )
        .order_by(ScoreExplanation.created_at.desc())
        .all()
    )
    items = []
    seen = set()
    for explanation in explanations:
        if explanation.target_id in seen:
            continue
        claim = db.get(Claim, explanation.target_id)
        if claim:
            items.append({"claim": claim_item(claim), "scoreExplanation": score_payload(explanation)})
            seen.add(explanation.target_id)
    return {"items": items}


@router.get("/disputed-claims", response_model=DisputedClaimsResponse)
def disputed_claims(db: Session = Depends(get_db)) -> dict:
    claims = (
        db.query(Claim)
        .filter(Claim.status.in_([ClaimStatus.disputed, ClaimStatus.contradicted, ClaimStatus.false]))
        .order_by(Claim.updated_at.desc())
        .all()
    )
    return {"items": [claim_item(claim) for claim in claims]}


@router.get("/claims-with-open-evidence-gaps", response_model=ClaimsWithOpenEvidenceGapsResponse)
def claims_with_open_evidence_gaps(db: Session = Depends(get_db)) -> dict:
    claims = (
        db.query(Claim)
        .join(EvidenceGap)
        .filter(EvidenceGap.status == EvidenceGapStatus.open)
        .distinct()
        .order_by(Claim.updated_at.desc())
        .all()
    )
    return {"items": [claim_item(claim) for claim in claims]}
