from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models import DataOrigin, Entity
from app.services.extraction.extraction_schemas import EntityCandidate


def resolve_entity(db: Session, candidate: EntityCandidate, *, data_origin: DataOrigin = DataOrigin.review_approved) -> Entity:
    existing = db.query(Entity).filter(func.lower(Entity.name) == candidate.name.lower()).first()
    if existing is not None:
        aliases = set(existing.aliases or [])
        aliases.update(candidate.aliases)
        existing.aliases = sorted(aliases) if aliases else existing.aliases
        if data_origin == DataOrigin.review_approved and existing.data_origin in {DataOrigin.seed, DataOrigin.fixture, DataOrigin.manual}:
            existing.data_origin = data_origin
        return existing
    entity = Entity(name=candidate.name, entity_type=candidate.entityType, aliases=candidate.aliases or None, data_origin=data_origin)
    db.add(entity)
    db.flush()
    return entity
