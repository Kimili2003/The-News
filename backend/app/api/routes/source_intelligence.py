from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.api.schemas import (
    ClaimIndependenceResponse,
    EvidenceGapCreateRequest,
    EvidenceGapListResponse,
    EvidenceGapPatchRequest,
    EvidenceGapResponse,
    SourceConflictMatrixResponse,
    SourceRegistryListResponse,
    SourceRegistryPatchRequest,
    SourceRegistryRequest,
    SourceRegistryResponse,
    SourceRelationshipCreateRequest,
    SourceRelationshipListResponse,
    SourceRelationshipResponse,
    SourceReliabilityLedgerCreateRequest,
    SourceReliabilityLedgerListResponse,
    SourceReliabilityLedgerResponse,
    SourceReliabilitySummaryResponse,
    SourceUsageEvaluationRequest,
    SourceUsageEvaluationResponse,
    SourceUsagePolicyListResponse,
    SourceUsagePolicyResponse,
)
from app.models.enums import SourceType
from app.services import source_intelligence_service

router = APIRouter(tags=["source-intelligence"])


@router.get("/source-registry", response_model=SourceRegistryListResponse)
def list_source_registry(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> dict:
    return source_intelligence_service.list_source_registry(db, limit=limit, offset=offset)


@router.get("/source-registry/{registry_id}", response_model=SourceRegistryResponse)
def get_source_registry(registry_id: UUID, db: Session = Depends(get_db)) -> dict:
    return source_intelligence_service.get_source_registry(db, registry_id)


@router.get("/sources/{source_id}/registry", response_model=SourceRegistryResponse)
def get_registry_for_source(source_id: UUID, db: Session = Depends(get_db)) -> dict:
    return source_intelligence_service.get_registry_for_source(db, source_id)


@router.post("/sources/{source_id}/registry", response_model=SourceRegistryResponse, status_code=201)
def create_registry_for_source(source_id: UUID, payload: SourceRegistryRequest, db: Session = Depends(get_db)) -> dict:
    return source_intelligence_service.create_registry_for_source(db, source_id, payload)


@router.patch("/source-registry/{registry_id}", response_model=SourceRegistryResponse)
def update_source_registry(registry_id: UUID, payload: SourceRegistryPatchRequest, db: Session = Depends(get_db)) -> dict:
    return source_intelligence_service.update_source_registry(db, registry_id, payload)


@router.get("/source-usage-policies", response_model=SourceUsagePolicyListResponse)
def list_source_usage_policies() -> dict:
    return source_intelligence_service.list_source_usage_policies()


@router.post("/source-usage-policies/evaluate", response_model=SourceUsageEvaluationResponse)
def evaluate_source_usage(payload: SourceUsageEvaluationRequest, db: Session = Depends(get_db)) -> dict:
    return source_intelligence_service.evaluate_source_usage(db, payload)


@router.get("/source-usage-policies/{source_type}", response_model=SourceUsagePolicyResponse)
def get_source_usage_policy(source_type: SourceType) -> dict:
    return source_intelligence_service.get_source_usage_policy(source_type)


@router.get("/sources/{source_id}/relationships", response_model=SourceRelationshipListResponse)
def list_source_relationships(source_id: UUID, db: Session = Depends(get_db)) -> dict:
    return source_intelligence_service.list_source_relationships(db, source_id)


@router.post("/source-relationships", response_model=SourceRelationshipResponse, status_code=201)
def create_source_relationship(payload: SourceRelationshipCreateRequest, db: Session = Depends(get_db)) -> dict:
    return source_intelligence_service.create_source_relationship(db, payload)


@router.get("/claims/{claim_id}/independence", response_model=ClaimIndependenceResponse)
def get_claim_independence(claim_id: UUID, db: Session = Depends(get_db)) -> dict:
    return source_intelligence_service.get_claim_independence(db, claim_id)


@router.post("/claims/{claim_id}/recompute-independence", response_model=ClaimIndependenceResponse)
def recompute_claim_independence(claim_id: UUID, db: Session = Depends(get_db)) -> dict:
    return source_intelligence_service.recompute_claim_independence(db, claim_id)


@router.get("/claims/{claim_id}/evidence-gaps", response_model=EvidenceGapListResponse)
def list_evidence_gaps(claim_id: UUID, db: Session = Depends(get_db)) -> dict:
    return source_intelligence_service.list_evidence_gaps(db, claim_id)


@router.post("/claims/{claim_id}/evidence-gaps", response_model=EvidenceGapResponse, status_code=201)
def create_evidence_gap(claim_id: UUID, payload: EvidenceGapCreateRequest, db: Session = Depends(get_db)) -> dict:
    return source_intelligence_service.create_evidence_gap(db, claim_id, payload)


@router.patch("/evidence-gaps/{gap_id}", response_model=EvidenceGapResponse)
def update_evidence_gap(gap_id: UUID, payload: EvidenceGapPatchRequest, db: Session = Depends(get_db)) -> dict:
    return source_intelligence_service.update_evidence_gap(db, gap_id, payload)


@router.get("/sources/{source_id}/reliability-ledger", response_model=SourceReliabilityLedgerListResponse)
def list_reliability_ledger(source_id: UUID, db: Session = Depends(get_db)) -> dict:
    return source_intelligence_service.list_reliability_ledger(db, source_id)


@router.post("/sources/{source_id}/reliability-ledger", response_model=SourceReliabilityLedgerResponse, status_code=201)
def create_reliability_ledger_entry(
    source_id: UUID,
    payload: SourceReliabilityLedgerCreateRequest,
    db: Session = Depends(get_db),
) -> dict:
    return source_intelligence_service.create_reliability_ledger_entry(db, source_id, payload)


@router.get("/sources/{source_id}/reliability-summary", response_model=SourceReliabilitySummaryResponse)
def get_reliability_summary(source_id: UUID, db: Session = Depends(get_db)) -> dict:
    return source_intelligence_service.reliability_summary(db, source_id)


@router.get("/events/{event_id}/source-conflict-matrix", response_model=SourceConflictMatrixResponse)
def get_source_conflict_matrix(event_id: UUID, db: Session = Depends(get_db)) -> dict:
    return source_intelligence_service.source_conflict_matrix(db, event_id)
