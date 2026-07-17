from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.api.schemas import SourceCreateRequest, SourcePatchRequest, SourceResponse, SourcesListResponse
from app.models.enums import SourceType
from app.services import sources_service

router = APIRouter(prefix="/sources", tags=["sources"])


@router.get("", response_model=SourcesListResponse)
def list_sources(
    sourceType: SourceType | None = None,
    minReliability: float | None = Query(default=None, ge=0, le=100),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> dict:
    return sources_service.list_sources(
        db,
        source_type=sourceType,
        min_reliability=minReliability,
        limit=limit,
        offset=offset,
    )


@router.get("/{source_id}", response_model=SourceResponse)
def get_source(source_id: UUID, db: Session = Depends(get_db)) -> dict:
    return sources_service.get_source(db, source_id)


@router.post("", response_model=SourceResponse, status_code=201)
def create_source(payload: SourceCreateRequest, db: Session = Depends(get_db)) -> dict:
    return sources_service.create_source(db, payload)


@router.patch("/{source_id}", response_model=SourceResponse)
def update_source(source_id: UUID, payload: SourcePatchRequest, db: Session = Depends(get_db)) -> dict:
    return sources_service.update_source(db, source_id, payload)

