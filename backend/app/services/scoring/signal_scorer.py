from sqlalchemy.orm import Session

from app.models import Claim, CommunitySignal
from app.models.enums import ClaimType
from app.services.scoring.scoring_schemas import SignalResult, clamp, score_band


IMPORTANT_ENTITY_TYPES = {
    "company": 75,
    "model": 70,
    "technology": 70,
    "paper": 65,
    "policy": 75,
    "regulator": 80,
    "government": 80,
    "repo": 65,
}


def _event_signals(db: Session, claim: Claim) -> list[CommunitySignal]:
    if not claim.event_id:
        return []
    return db.query(CommunitySignal).filter(CommunitySignal.event_id == claim.event_id).all()


def _entity_importance(claim: Claim) -> float:
    if not claim.claim_entities:
        return 50
    values = []
    for link in claim.claim_entities:
        entity_type = (link.entity.entity_type or "").lower()
        values.append(IMPORTANT_ENTITY_TYPES.get(entity_type, 50))
    return max(values) if values else 50


def score_claim_signal(db: Session, claim: Claim) -> SignalResult:
    signals = _event_signals(db, claim)
    reasons: list[str] = []
    limitations: list[str] = []

    if signals:
        community_volume = clamp(max(float(signal.volume_score or 0) for signal in signals))
        platforms = {signal.platform for signal in signals}
        cross_platform_presence = clamp(min(len(platforms) * 35, 100))
        credibility_hint = clamp(sum(float(signal.credibility_score or 0) for signal in signals) / len(signals))
        reasons.append("Community discussion contributes to Signal Score only.")
    else:
        community_volume = 0
        cross_platform_presence = 0
        credibility_hint = 0
        limitations.append("No stored community-signal records were available.")

    growth_rate = 50
    limitations.append("Growth-rate history is not yet available; a neutral component was used.")
    entity_importance = _entity_importance(claim)
    novelty_score = 50
    limitations.append("Novelty is not yet backed by event clustering; a neutral component was used.")

    if claim.claim_type == ClaimType.community_signal:
        community_volume = max(community_volume, 65)
        reasons.append("Community-signal claims may carry high signal while remaining low confidence.")

    components = {
        "communityVolume": clamp(community_volume),
        "growthRate": clamp(growth_rate),
        "entityImportance": clamp(entity_importance),
        "crossPlatformPresence": clamp(cross_platform_presence),
        "noveltyScore": clamp(novelty_score),
        "credibilityHint": clamp(credibility_hint),
    }
    score = clamp(
        components["communityVolume"] * 0.25
        + components["growthRate"] * 0.25
        + components["entityImportance"] * 0.20
        + components["crossPlatformPresence"] * 0.15
        + components["noveltyScore"] * 0.10
        + components["credibilityHint"] * 0.05
    )
    return SignalResult(
        score=score,
        band=score_band(score),
        components=components,
        reasons=reasons,
        limitations=list(dict.fromkeys(limitations)),
    )
