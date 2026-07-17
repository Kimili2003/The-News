from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.api.errors import api_error
from app.api.schemas import EvidenceDetailResponse, EvidenceListResponse
from app.services import evidence_service

router = APIRouter(prefix="/evidence", tags=["evidence"])


@router.get("", response_model=EvidenceListResponse)
def list_evidence(claimId: UUID | None = Query(default=None), db: Session = Depends(get_db)) -> dict:
    if claimId is None:
        raise api_error(400, "CLAIM_ID_REQUIRED", "claimId query parameter is required.")
    return evidence_service.list_evidence_by_claim(db, claimId)


@router.get("/{evidence_id}", response_model=EvidenceDetailResponse)
def get_evidence(evidence_id: UUID, db: Session = Depends(get_db)) -> dict:
    return evidence_service.get_evidence(db, evidence_id)

