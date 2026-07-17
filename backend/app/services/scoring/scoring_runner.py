from uuid import UUID

from sqlalchemy.orm import Session

from app.api.errors import api_error
from app.models import Claim, Event, PipelineRunStatus, PipelineStepStatus, ScoringRun
from app.services.scoring.confidence_scorer import score_claim_confidence
from app.services.scoring.dispute_scorer import calculate_claim_status
from app.services.scoring.event_score_aggregator import recompute_event_scores
from app.services.scoring.score_explainer import upsert_claim_explanation
from app.services.scoring.scoring_audit_logger import add_step, create_run, finish_run
from app.services.scoring.scoring_schemas import ClaimScoreResult
from app.services.scoring.signal_scorer import score_claim_signal


def claim_or_404(db: Session, claim_id: UUID) -> Claim:
    claim = db.get(Claim, claim_id)
    if claim is None:
        raise api_error(404, "CLAIM_NOT_FOUND", "Claim was not found.", {"claimId": str(claim_id)})
    return claim


def event_or_404(db: Session, event_id: UUID) -> Event:
    event = db.get(Event, event_id)
    if event is None:
        raise api_error(404, "EVENT_NOT_FOUND", "Event was not found.", {"eventId": str(event_id)})
    return event


def score_claim(db: Session, claim: Claim) -> ClaimScoreResult:
    confidence = score_claim_confidence(db, claim)
    signal = score_claim_signal(db, claim)
    dispute = calculate_claim_status(claim, confidence)
    claim.confidence_score = confidence.score
    claim.status = dispute.status
    claim.evidence_count = len(claim.evidence_items)
    claim.contradiction_count = confidence.contradiction_count
    result = ClaimScoreResult(
        claim_id=claim.id,
        confidence=confidence,
        signal=signal,
        dispute=dispute,
        status=dispute.status,
    )
    upsert_claim_explanation(db, result)
    return result


def recompute_claim(db: Session, claim_id: UUID) -> ScoringRun:
    run = create_run(db, target_type="claim", target_id=claim_id)
    try:
        claim = claim_or_404(db, claim_id)
        score_claim(db, claim)
        add_step(db, run, step_name="score_claim", items_processed=1)
        recompute_event_scores(db, claim.event)
        add_step(db, run, step_name="aggregate_event", items_processed=1)
        finish_run(db, run, status=PipelineRunStatus.succeeded, claims_scored=1, events_updated=1)
        db.commit()
    except Exception as exc:
        add_step(db, run, step_name="score_claim", status=PipelineStepStatus.failed, error_message=str(exc))
        finish_run(db, run, status=PipelineRunStatus.failed, error_message=str(exc))
        db.commit()
        raise
    db.refresh(run)
    return run


def recompute_event(db: Session, event_id: UUID) -> ScoringRun:
    run = create_run(db, target_type="event", target_id=event_id)
    try:
        event = event_or_404(db, event_id)
        claims_scored = 0
        for claim in event.claims:
            score_claim(db, claim)
            claims_scored += 1
        add_step(db, run, step_name="score_event_claims", items_processed=claims_scored)
        recompute_event_scores(db, event)
        add_step(db, run, step_name="aggregate_event", items_processed=1)
        finish_run(db, run, status=PipelineRunStatus.succeeded, claims_scored=claims_scored, events_updated=1)
        db.commit()
    except Exception as exc:
        add_step(db, run, step_name="score_event", status=PipelineStepStatus.failed, error_message=str(exc))
        finish_run(db, run, status=PipelineRunStatus.failed, error_message=str(exc))
        db.commit()
        raise
    db.refresh(run)
    return run


def recompute_all(db: Session) -> ScoringRun:
    run = create_run(db, target_type="all", metadata={"scope": "all_claims_and_events"})
    try:
        claims_scored = 0
        for claim in db.query(Claim).all():
            score_claim(db, claim)
            claims_scored += 1
        add_step(db, run, step_name="score_all_claims", items_processed=claims_scored)
        events_updated = 0
        for event in db.query(Event).all():
            recompute_event_scores(db, event)
            events_updated += 1
        add_step(db, run, step_name="aggregate_all_events", items_processed=events_updated)
        status = PipelineRunStatus.succeeded
        finish_run(db, run, status=status, claims_scored=claims_scored, events_updated=events_updated)
        db.commit()
    except Exception as exc:
        add_step(db, run, step_name="recompute_all", status=PipelineStepStatus.failed, error_message=str(exc))
        finish_run(db, run, status=PipelineRunStatus.failed, error_message=str(exc))
        db.commit()
        raise
    db.refresh(run)
    return run
