from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.api.schemas import (
    AdminEventCandidateResponse,
    RawItemAttachToEventRequest,
    RawItemAttachToEventResponse,
    RawItemCreateEventCandidateRequest,
    RawItemDuplicatesResponse,
    RawItemListResponse,
    RawItemPatchRequest,
    RawItemResponse,
)
from app.models import DataOrigin, RawItemReviewStatus, SourceType
from app.services import admin_raw_items_service

router = APIRouter(prefix="/admin/raw-items", tags=["admin-raw-items"])


@router.get("", response_model=RawItemListResponse)
def list_raw_items(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    review_status: RawItemReviewStatus | None = Query(default=None, alias="reviewStatus"),
    data_origin: DataOrigin | None = Query(default=None, alias="dataOrigin"),
    source_type: SourceType | None = Query(default=None, alias="sourceType"),
    source_id: UUID | None = Query(default=None, alias="sourceId"),
    db: Session = Depends(get_db),
) -> dict:
    return admin_raw_items_service.list_raw_items(
        db,
        limit=limit,
        offset=offset,
        review_status=review_status,
        data_origin=data_origin,
        source_type=source_type,
        source_id=source_id,
    )


@router.get("/{raw_item_id}", response_model=RawItemResponse)
def get_raw_item(raw_item_id: UUID, db: Session = Depends(get_db)) -> dict:
    return admin_raw_items_service.get_raw_item(db, raw_item_id)


@router.patch("/{raw_item_id}", response_model=RawItemResponse)
def update_raw_item(raw_item_id: UUID, payload: RawItemPatchRequest, db: Session = Depends(get_db)) -> dict:
    return admin_raw_items_service.update_raw_item(db, raw_item_id, payload)


@router.post("/{raw_item_id}/ignore", response_model=RawItemResponse)
def ignore_raw_item(raw_item_id: UUID, db: Session = Depends(get_db)) -> dict:
    return admin_raw_items_service.ignore_raw_item(db, raw_item_id)


@router.post("/{raw_item_id}/create-event-candidate", response_model=AdminEventCandidateResponse, status_code=201)
def create_event_candidate(
    raw_item_id: UUID,
    payload: RawItemCreateEventCandidateRequest,
    db: Session = Depends(get_db),
) -> dict:
    return admin_raw_items_service.create_event_candidate(db, raw_item_id, payload)


@router.post("/{raw_item_id}/attach-to-event", response_model=RawItemAttachToEventResponse)
def attach_to_event(raw_item_id: UUID, payload: RawItemAttachToEventRequest, db: Session = Depends(get_db)) -> dict:
    return admin_raw_items_service.attach_to_event(db, raw_item_id, payload)


@router.get("/{raw_item_id}/duplicates", response_model=RawItemDuplicatesResponse)
def duplicates_for_raw_item(raw_item_id: UUID, db: Session = Depends(get_db)) -> dict:
    return admin_raw_items_service.duplicates_for_raw_item(db, raw_item_id)
