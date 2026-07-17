from uuid import UUID

from sqlalchemy.orm import Session

from app.api.serializers import evidence_gap_item
from app.models import EvidenceGap
from app.models.enums import EvidenceGapStatus, WatchlistMatchedObjectType
from app.services.personalization.watchlist_matcher import claim_ids_for_watchlist, reasons_for_object
from app.services.data_origin_guard import claim_lineage_allowed


def evidence_gaps_for_watchlist(db: Session, watchlist_id: UUID) -> list[dict]:
    claim_ids = claim_ids_for_watchlist(db, watchlist_id)
    if not claim_ids:
        return []
    gaps = [
        gap
        for gap in db.query(EvidenceGap).filter(EvidenceGap.claim_id.in_(claim_ids), EvidenceGap.status == EvidenceGapStatus.open).all()
        if gap.claim and claim_lineage_allowed(gap.claim)
    ]
    return [_gap_payload(db, watchlist_id, gap) for gap in gaps]


def list_watchlist_evidence_gaps(db: Session, watchlist_id: UUID) -> dict:
    return {"items": evidence_gaps_for_watchlist(db, watchlist_id)}


def _gap_payload(db: Session, watchlist_id: UUID, gap: EvidenceGap) -> dict:
    payload = evidence_gap_item(gap)
    payload["matchReasons"] = reasons_for_object(db, watchlist_id, WatchlistMatchedObjectType.claim, gap.claim_id)
    return payload
