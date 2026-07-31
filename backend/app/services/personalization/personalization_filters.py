from dataclasses import replace
from uuid import UUID

from sqlalchemy.orm import Query, Session

from app.models import Claim, Evidence
from app.services.personalization.watchlist_matcher import claim_ids_for_watchlist, event_ids_for_watchlist, source_ids_for_watchlist
from app.services.personalization.watchlist_service import watchlist_or_404


def apply_watchlist_filter(db: Session, filters, watchlist_id: UUID | None):
    if watchlist_id is None:
        return filters
    watchlist_or_404(db, watchlist_id)
    return replace(
        filters,
        watchlist_id=watchlist_id,
        watchlist_event_ids=tuple(event_ids_for_watchlist(db, watchlist_id)),
        watchlist_claim_ids=tuple(claim_ids_for_watchlist(db, watchlist_id)),
    )


def restrict_claim_query_to_watchlist(db: Session, query: Query, watchlist_id: UUID) -> Query:
    claim_ids = claim_ids_for_watchlist(db, watchlist_id)
    if not claim_ids:
        return query.filter(Claim.id.is_(None))
    return query.filter(Claim.id.in_(claim_ids))


def evidence_allowed_by_watchlist(db: Session, evidence: Evidence, watchlist_id: UUID) -> bool:
    claim_ids = claim_ids_for_watchlist(db, watchlist_id)
    event_ids = event_ids_for_watchlist(db, watchlist_id)
    source_ids = source_ids_for_watchlist(db, watchlist_id)
    return evidence.claim_id in claim_ids or evidence.claim.event_id in event_ids or evidence.source_id in source_ids
