from decimal import Decimal

from sqlalchemy.orm import Session

from app.models import Claim, Event
from app.models.enums import ClaimStatus, ClaimType, EventStatus
from app.services.scoring.score_explainer import upsert_event_explanation
from app.services.scoring.scoring_schemas import EventScoreResult, clamp, score_band


def aggregate_event_score(db: Session, event: Event) -> EventScoreResult:
    claims = list(event.claims)
    reasons: list[str] = []
    limitations: list[str] = []
    evidence_gaps: list[dict] = []

    if not claims:
        confidence_score = 0
        signal_score = float(event.signal_score or 0)
        status = EventStatus.developing
        limitations.append("No scored claims are attached to this event.")
    else:
        weighted_sum = 0.0
        weight_total = 0.0
        signal_values = [float(event.signal_score or 0)]
        for claim in claims:
            weight = 1.0
            if claim.claim_type == ClaimType.verified_fact:
                weight = 1.4
            elif claim.claim_type in {ClaimType.opinion, ClaimType.prediction, ClaimType.community_signal}:
                weight = 0.6
            weighted_sum += float(claim.confidence_score or 0) * weight
            weight_total += weight
            latest = _latest_claim_explanation(db, claim)
            if latest:
                signal_values.append(float(latest.signal_score or 0))
                evidence_gaps.extend(latest.evidence_gaps_json or [])
        confidence_score = clamp(weighted_sum / weight_total if weight_total else 0)
        signal_score = clamp(max(signal_values) if signal_values else 0)

        statuses = {claim.status for claim in claims}
        if ClaimStatus.false in statuses and confidence_score < 45:
            status = EventStatus.debunked
        elif statuses.intersection({ClaimStatus.disputed, ClaimStatus.contradicted}):
            status = EventStatus.disputed
            reasons.append("Disputed or contradicted claims influence event status.")
        elif confidence_score >= 85 and any(claim.status == ClaimStatus.confirmed for claim in claims):
            status = EventStatus.confirmed
        elif signal_score >= 65 and confidence_score < 45:
            status = EventStatus.weak_signal
            limitations.append("High signal does not make this event high confidence.")
        else:
            status = EventStatus.developing

    components = {
        "claimConfidenceAverage": confidence_score,
        "eventSignalScore": signal_score,
        "claimCount": len(claims),
        "disputedClaimCount": sum(1 for claim in claims if claim.status in {ClaimStatus.disputed, ClaimStatus.contradicted}),
    }
    importance_score = clamp(max(float(event.importance_score or 0), confidence_score * 0.55 + signal_score * 0.45))
    return EventScoreResult(
        event_id=event.id,
        confidence_score=confidence_score,
        confidence_band=score_band(confidence_score),
        signal_score=signal_score,
        signal_band=score_band(signal_score),
        status=status,
        importance_score=importance_score,
        components=components,
        reasons=reasons,
        limitations=list(dict.fromkeys(limitations)),
        evidence_gaps=evidence_gaps,
    )


def recompute_event_scores(db: Session, event: Event) -> EventScoreResult:
    result = aggregate_event_score(db, event)
    event.confidence_score = Decimal(str(result.confidence_score))
    event.signal_score = Decimal(str(result.signal_score))
    event.importance_score = Decimal(str(result.importance_score))
    event.status = result.status
    upsert_event_explanation(db, result)
    return result


def _latest_claim_explanation(db: Session, claim: Claim):
    from app.models import ScoreExplanation

    return (
        db.query(ScoreExplanation)
        .filter(ScoreExplanation.target_type == "claim", ScoreExplanation.target_id == claim.id)
        .order_by(ScoreExplanation.created_at.desc())
        .first()
    )
