from uuid import UUID

from sqlalchemy.orm import Session

from app.api.errors import api_error
from app.api.serializers import source_item
from app.api.schemas import SourceCreateRequest, SourcePatchRequest
from app.models import Source
from app.models.enums import SourceType


def source_or_404(db: Session, source_id: UUID) -> Source:
    source = db.get(Source, source_id)
    if source is None:
        raise api_error(404, "SOURCE_NOT_FOUND", "Source was not found.", {"sourceId": str(source_id)})
    return source


def list_sources(
    db: Session,
    *,
    source_type: SourceType | None,
    min_reliability: float | None,
    limit: int,
    offset: int,
) -> dict:
    query = db.query(Source)
    if source_type:
        query = query.filter(Source.source_type == source_type)
    if min_reliability is not None:
        query = query.filter(Source.reliability_score >= min_reliability)
    total = query.count()
    sources = query.order_by(Source.name.asc()).offset(offset).limit(limit).all()
    return {"items": [source_item(source) for source in sources], "limit": limit, "offset": offset, "total": total}


def get_source(db: Session, source_id: UUID) -> dict:
    return {"source": source_item(source_or_404(db, source_id))}


def create_source(db: Session, payload: SourceCreateRequest) -> dict:
    source = Source(
        name=payload.name,
        url=payload.url,
        source_type=payload.sourceType,
        reliability_score=payload.reliabilityScore,
        domain_expertise=payload.domainExpertise,
    )
    db.add(source)
    db.commit()
    db.refresh(source)
    return {"source": source_item(source)}


def update_source(db: Session, source_id: UUID, payload: SourcePatchRequest) -> dict:
    source = source_or_404(db, source_id)
    update_data = payload.model_dump(exclude_unset=True)
    field_map = {
        "sourceType": "source_type",
        "reliabilityScore": "reliability_score",
        "domainExpertise": "domain_expertise",
    }
    for field, value in update_data.items():
        setattr(source, field_map.get(field, field), value)
    db.commit()
    db.refresh(source)
    return {"source": source_item(source)}

