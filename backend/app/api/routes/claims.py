from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.api.errors import api_error
from app.api.schemas import ClaimDetailResponse, ClaimEvidenceResponse, ClaimSearchResponse, ScoreExplanationResponse, ScoreResponse
from app.api.serializers import score_payload
from app.models.enums import ClaimStatus, ClaimType
from app.services import claims_service
from app.services.scoring.score_explainer import latest_explanation

router = APIRouter(prefix="/claims", tags=["claims"])


@router.get("/search", response_model=ClaimSearchResponse)
def search_claims(
    q: str = Query(min_length=1),
    claimType: ClaimType | None = None,
    status: ClaimStatus | None = None,
    minConfidence: float | None = Query(default=None, ge=0, le=100),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> dict:
    return claims_service.search_claims(
        db,
        query_text=q,
        claim_type=claimType,
        status=status,
        min_confidence=minConfidence,
        limit=limit,
        offset=offset,
    )


@router.get("/{claim_id}", response_model=ClaimDetailResponse)
def get_claim(claim_id: UUID, db: Session = Depends(get_db)) -> dict:
    return claims_service.get_claim(db, claim_id)


@router.get("/{claim_id}/evidence", response_model=ClaimEvidenceResponse)
def get_claim_evidence(claim_id: UUID, db: Session = Depends(get_db)) -> dict:
    return claims_service.list_claim_evidence(db, claim_id)


@router.get("/{claim_id}/score", response_model=ScoreResponse)
def get_claim_score(claim_id: UUID, db: Session = Depends(get_db)) -> dict:
    claims_service.claim_or_404(db, claim_id)
    explanation = latest_explanation(db, target_type="claim", target_id=claim_id)
    if explanation is None:
        raise api_error(
            404, "SCORE_NOT_FOUND", "No stored score exists for this claim. Recompute scoring first.", {"claimId": str(claim_id)}
        )
    return {"score": score_payload(explanation)}


@router.get("/{claim_id}/score-explanation", response_model=ScoreExplanationResponse)
def get_claim_score_explanation(claim_id: UUID, db: Session = Depends(get_db)) -> dict:
    claims_service.claim_or_404(db, claim_id)
    explanation = latest_explanation(db, target_type="claim", target_id=claim_id)
    if explanation is None:
        raise api_error(
            404, "SCORE_EXPLANATION_NOT_FOUND", "No stored score explanation exists for this claim.", {"claimId": str(claim_id)}
        )
    return {"scoreExplanation": score_payload(explanation)}
