from uuid import UUID

from app.models import Claim, Entity

BROAD_ENTITY_TYPES = {"company", "organization", "source", "topic"}


def claim_entity_ids(claim: Claim) -> set[UUID]:
    return {link.entity_id for link in claim.claim_entities}


def broad_entity_ids(claim: Claim) -> set[UUID]:
    return {link.entity_id for link in claim.claim_entities if link.entity and link.entity.entity_type in BROAD_ENTITY_TYPES}


def entity_overlap_score(left: set[UUID], right: set[UUID]) -> float:
    union = left | right
    if not union:
        return 0
    return 100 * len(left & right) / len(union)


def shared_entities(left: list[Entity], right: list[Entity]) -> list[Entity]:
    right_ids = {entity.id for entity in right}
    return [entity for entity in left if entity.id in right_ids]
