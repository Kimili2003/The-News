from datetime import datetime, timezone
from uuid import UUID

from app.models import Claim, Event, WatchlistMatch
from app.models.enums import ClaimStatus, ClaimType, EventStatus

DISPUTED_CLAIM_STATUSES = {ClaimStatus.disputed, ClaimStatus.contradicted, ClaimStatus.false}
CONFIRMED_EVENT_STATUSES = {EventStatus.confirmed, EventStatus.resolved}
DEVELOPING_EVENT_STATUSES = {EventStatus.developing, EventStatus.reported}


def rank_event(event: Event, matches: list[WatchlistMatch], *, section: str) -> float:
    match_score = max((float(match.match_score) for match in matches), default=0)
    confidence = float(event.confidence_score or 0) / 100
    signal = float(event.signal_score or 0) / 100
    importance = float(event.importance_score or 0) / 100
    recency = _recency_score(event.last_updated_at or event.created_at)
    if section == "confirmed":
        status_weight = 0.3 if event.status in CONFIRMED_EVENT_STATUSES else -1.0
        return match_score * 0.35 + confidence * 0.35 + importance * 0.15 + recency * 0.15 + status_weight
    if section == "rising":
        return match_score * 0.35 + signal * 0.4 + recency * 0.15 + importance * 0.1
    if section == "disputed":
        return match_score * 0.35 + signal * 0.2 + recency * 0.15 + 0.3
    return match_score * 0.35 + confidence * 0.2 + signal * 0.2 + recency * 0.15 + importance * 0.1


def rank_claim(claim: Claim, matches: list[WatchlistMatch], *, section: str) -> float:
    match_score = max((float(match.match_score) for match in matches), default=0)
    confidence = float(claim.confidence_score or 0) / 100
    evidence = min((claim.evidence_count or 0) / 5, 1)
    dispute = 1 if claim.status in DISPUTED_CLAIM_STATUSES or claim.contradiction_count else 0
    if section == "disputed":
        return match_score * 0.35 + dispute * 0.35 + evidence * 0.15 + confidence * 0.15
    if claim.claim_type == ClaimType.community_signal:
        confidence = min(confidence, 0.35)
    return match_score * 0.45 + confidence * 0.35 + evidence * 0.2


def _recency_score(value: datetime | None) -> float:
    if value is None:
        return 0
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    days = max((datetime.now(timezone.utc) - value).days, 0)
    return max(0.0, 1.0 - min(days, 30) / 30)
