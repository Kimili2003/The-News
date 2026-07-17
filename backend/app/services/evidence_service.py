from uuid import UUID

from sqlalchemy.orm import Session

from app.api.errors import api_error
from app.api.serializers import claim_item, evidence_item
from app.models import Evidence
from app.services.data_origin_guard import evidence_lineage_allowed


def evidence_or_404(db: Session, evidence_id: UUID) -> Evidence:
    evidence = db.get(Evidence, evidence_id)
    if evidence is None or not evidence_lineage_allowed(evidence):
        raise api_error(404, "EVIDENCE_NOT_FOUND", "Evidence was not found.", {"evidenceId": str(evidence_id)})
    return evidence


def get_evidence(db: Session, evidence_id: UUID) -> dict:
    evidence = evidence_or_404(db, evidence_id)
    return {**evidence_item(evidence), "claim": claim_item(evidence.claim)}


def list_evidence_by_claim(db: Session, claim_id: UUID) -> dict:
    items = [item for item in db.query(Evidence).filter(Evidence.claim_id == claim_id).all() if evidence_lineage_allowed(item)]
    return {"items": [evidence_item(item) for item in items]}
