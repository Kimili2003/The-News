from uuid import UUID

from sqlalchemy.orm import Session

from app.api.errors import api_error
from app.api.serializers import claim_item, entity_ref, evidence_item
from app.models import Claim, Evidence
from app.models.enums import ClaimStatus, ClaimType
from app.services.data_origin_guard import claim_lineage_allowed, evidence_lineage_allowed, query_without_dev_origins


def claim_or_404(db: Session, claim_id: UUID) -> Claim:
    claim = db.get(Claim, claim_id)
    if claim is None or not claim_lineage_allowed(claim):
        raise api_error(404, "CLAIM_NOT_FOUND", "Claim was not found.", {"claimId": str(claim_id)})
    return claim


def get_claim(db: Session, claim_id: UUID) -> dict:
    claim = claim_or_404(db, claim_id)
    return {
        **claim_item(claim),
        "entities": [entity_ref(link.entity, link.role) for link in claim.claim_entities],
    }


def list_claim_evidence(db: Session, claim_id: UUID) -> dict:
    claim_or_404(db, claim_id)
    items = [item for item in db.query(Evidence).filter(Evidence.claim_id == claim_id).all() if evidence_lineage_allowed(item)]
    return {"claimId": claim_id, "items": [evidence_item(item) for item in items]}


def search_claims(
    db: Session,
    *,
    query_text: str,
    claim_type: ClaimType | None,
    status: ClaimStatus | None,
    min_confidence: float | None,
    limit: int,
    offset: int,
) -> dict:
    query = query_without_dev_origins(db.query(Claim), Claim).filter(Claim.text.ilike(f"%{query_text}%"))
    if claim_type:
        query = query.filter(Claim.claim_type == claim_type)
    if status:
        query = query.filter(Claim.status == status)
    if min_confidence is not None:
        query = query.filter(Claim.confidence_score >= min_confidence)
    total = query.count()
    claims = query.order_by(Claim.created_at.desc()).offset(offset).limit(limit).all()
    return {
        "query": query_text,
        "items": [
            {
                **claim_item(claim),
                "entities": [entity_ref(link.entity, link.role) for link in claim.claim_entities],
            }
            for claim in claims
        ],
        "limit": limit,
        "offset": offset,
        "total": total,
    }
