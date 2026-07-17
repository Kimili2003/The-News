from decimal import Decimal
from uuid import UUID

from sqlalchemy.orm import Session

from app.models import ScoreExplanation
from app.services.scoring.scoring_schemas import (
    ClaimScoreResult,
    EventScoreResult,
)


def _merge_components(*component_sets: dict[str, float]) -> dict[str, float]:
    merged: dict[str, float] = {}
    for components in component_sets:
        merged.update(components)
    return merged


def upsert_claim_explanation(db: Session, result: ClaimScoreResult) -> ScoreExplanation:
    explanation = ScoreExplanation(
        target_type="claim",
        target_id=result.claim_id,
        confidence_score=Decimal(str(result.confidence.score)),
        signal_score=Decimal(str(result.signal.score)),
        status=result.status.value,
        components_json=_merge_components(result.confidence.components, result.signal.components),
        reasons_json=list(dict.fromkeys(result.confidence.reasons + result.signal.reasons + result.dispute.reasons)),
        limitations_json=list(dict.fromkeys(result.confidence.limitations + result.signal.limitations + result.dispute.limitations)),
        evidence_gaps_json=result.confidence.evidence_gaps,
    )
    db.add(explanation)
    db.flush()
    return explanation


def upsert_event_explanation(db: Session, result: EventScoreResult) -> ScoreExplanation:
    explanation = ScoreExplanation(
        target_type="event",
        target_id=result.event_id,
        confidence_score=Decimal(str(result.confidence_score)),
        signal_score=Decimal(str(result.signal_score)),
        status=result.status.value,
        components_json=result.components,
        reasons_json=list(dict.fromkeys(result.reasons)),
        limitations_json=list(dict.fromkeys(result.limitations)),
        evidence_gaps_json=result.evidence_gaps,
    )
    db.add(explanation)
    db.flush()
    return explanation


def latest_explanation(db: Session, *, target_type: str, target_id: UUID) -> ScoreExplanation | None:
    return (
        db.query(ScoreExplanation)
        .filter(ScoreExplanation.target_type == target_type, ScoreExplanation.target_id == target_id)
        .order_by(ScoreExplanation.created_at.desc())
        .first()
    )


def explanation_payload(explanation: ScoreExplanation) -> dict:
    confidence_score = number(explanation.confidence_score)
    signal_score = number(explanation.signal_score)
    return {
        "id": explanation.id,
        "targetType": explanation.target_type,
        "targetId": explanation.target_id,
        "claimId": explanation.target_id if explanation.target_type == "claim" else None,
        "eventId": explanation.target_id if explanation.target_type == "event" else None,
        "confidenceScore": confidence_score,
        "confidenceBand": _band(confidence_score),
        "signalScore": signal_score,
        "signalBand": _band(signal_score),
        "status": explanation.status,
        "components": explanation.components_json,
        "reasons": explanation.reasons_json,
        "limitations": explanation.limitations_json,
        "evidenceGaps": explanation.evidence_gaps_json,
        "createdAt": explanation.created_at,
    }


def number(value) -> float:
    if value is None:
        return 0.0
    return float(value)


def _band(score: float) -> str:
    if score >= 85:
        return "high"
    if score >= 65:
        return "medium_high"
    if score >= 45:
        return "medium"
    if score >= 25:
        return "low"
    return "very_low"
