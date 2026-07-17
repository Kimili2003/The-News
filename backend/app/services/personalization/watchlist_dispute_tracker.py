from uuid import UUID

from sqlalchemy.orm import Session

from app.api.serializers import claim_item
from app.models import Claim
from app.models.enums import ClaimStatus, WatchlistMatchedObjectType
from app.services.personalization.watchlist_matcher import claim_ids_for_watchlist, reasons_for_object
from app.services.data_origin_guard import claim_lineage_allowed

DISPUTED_STATUSES = {ClaimStatus.disputed, ClaimStatus.contradicted, ClaimStatus.false}


def disputed_claims_for_watchlist(db: Session, watchlist_id: UUID) -> list[dict]:
    claim_ids = claim_ids_for_watchlist(db, watchlist_id)
    if not claim_ids:
        return []
    claims = db.query(Claim).filter(Claim.id.in_(claim_ids), Claim.status.in_(DISPUTED_STATUSES)).all()
    items = []
    for claim in claims:
        if not claim_lineage_allowed(claim):
            continue
        payload = claim_item(claim)
        payload["matchReasons"] = reasons_for_object(db, watchlist_id, WatchlistMatchedObjectType.claim, claim.id)
        payload["warning"] = "Following this entity does not resolve the dispute or upgrade confidence."
        items.append(payload)
    return items


def list_watchlist_disputed_claims(db: Session, watchlist_id: UUID) -> dict:
    return {"items": disputed_claims_for_watchlist(db, watchlist_id)}
