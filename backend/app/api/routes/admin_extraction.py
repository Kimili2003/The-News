from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.api.errors import api_error
from app.api.schemas import (
    ExtractionReviewActionRequest,
    ExtractionReviewItemListResponse,
    ExtractionReviewItemResponse,
    ExtractionRunListResponse,
    ExtractionRunResponse,
    ExtractionRunResultsResponse,
    RawItemExtractedClaimsResponse,
    RawItemExtractionStatusResponse,
)
from app.api.serializers import extraction_review_item, extraction_run_item
from app.models import ExtractionReviewStatus, ExtractionReviewType, PipelineRunStatus
from app.services.extraction import admin_extraction_service, extraction_runner
from app.services.extraction.llm_provider import LLMProviderUnavailable

router = APIRouter(prefix="/admin", tags=["admin-extraction"])


@router.post("/raw-items/{raw_item_id}/run-extraction", response_model=ExtractionRunResponse)
def run_raw_item_extraction(raw_item_id: UUID, db: Session = Depends(get_db)) -> dict:
    run = extraction_runner.run_extraction_for_raw_item(db, raw_item_id)
    if run.status == PipelineRunStatus.failed and run.provider_name == "unconfigured":
        raise api_error(501, "LLM_PROVIDER_NOT_CONFIGURED", "No LLMProvider is configured for extraction.", {"runId": str(run.id)})
    return {"extractionRun": extraction_run_item(run)}


@router.get("/extraction-runs", response_model=ExtractionRunListResponse)
def list_extraction_runs(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> dict:
    return admin_extraction_service.list_runs(db, limit=limit, offset=offset)


@router.get("/extraction-runs/{run_id}", response_model=ExtractionRunResponse)
def get_extraction_run(run_id: UUID, db: Session = Depends(get_db)) -> dict:
    return admin_extraction_service.get_run(db, run_id)


@router.get("/extraction-runs/{run_id}/results", response_model=ExtractionRunResultsResponse)
def get_extraction_run_results(run_id: UUID, db: Session = Depends(get_db)) -> dict:
    return admin_extraction_service.get_run_results(db, run_id)


@router.get("/extraction-review-items", response_model=ExtractionReviewItemListResponse)
def list_extraction_review_items(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    status: ExtractionReviewStatus | None = Query(default=None),
    review_type: ExtractionReviewType | None = Query(default=None, alias="reviewType"),
    db: Session = Depends(get_db),
) -> dict:
    return admin_extraction_service.list_review_items(db, limit=limit, offset=offset, status=status, review_type=review_type)


@router.get("/extraction-review-items/{review_item_id}", response_model=ExtractionReviewItemResponse)
def get_extraction_review_item(review_item_id: UUID, db: Session = Depends(get_db)) -> dict:
    return admin_extraction_service.get_review_item(db, review_item_id)


@router.post("/extraction-review-items/{review_item_id}/approve", response_model=ExtractionReviewItemResponse)
def approve_extraction_review_item(
    review_item_id: UUID,
    payload: ExtractionReviewActionRequest | None = None,
    db: Session = Depends(get_db),
) -> dict:
    return admin_extraction_service.approve_review_item(db, review_item_id, (payload or ExtractionReviewActionRequest()).reviewerNotes)


@router.post("/extraction-review-items/{review_item_id}/reject", response_model=ExtractionReviewItemResponse)
def reject_extraction_review_item(
    review_item_id: UUID,
    payload: ExtractionReviewActionRequest | None = None,
    db: Session = Depends(get_db),
) -> dict:
    return admin_extraction_service.reject_review_item(db, review_item_id, (payload or ExtractionReviewActionRequest()).reviewerNotes)


@router.post("/extraction-review-items/{review_item_id}/request-revision", response_model=ExtractionReviewItemResponse)
def request_extraction_review_revision(
    review_item_id: UUID,
    payload: ExtractionReviewActionRequest | None = None,
    db: Session = Depends(get_db),
) -> dict:
    return admin_extraction_service.request_revision(db, review_item_id, (payload or ExtractionReviewActionRequest()).reviewerNotes)


@router.get("/raw-items/{raw_item_id}/extraction-status", response_model=RawItemExtractionStatusResponse)
def get_raw_item_extraction_status(raw_item_id: UUID, db: Session = Depends(get_db)) -> dict:
    return extraction_runner.extraction_status_for_raw_item(db, raw_item_id)


@router.get("/raw-items/{raw_item_id}/extracted-claims", response_model=RawItemExtractedClaimsResponse)
def get_raw_item_extracted_claims(raw_item_id: UUID, db: Session = Depends(get_db)) -> dict:
    result = extraction_runner.extracted_claims_for_raw_item(db, raw_item_id)
    return {"rawItemId": result["rawItemId"], "items": [extraction_review_item(item) for item in result["items"]]}
