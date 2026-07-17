from datetime import datetime

from sqlalchemy.orm import Session

from app.models import PipelineRunStatus, PipelineStepStatus, ScoringRun, ScoringRunStep


STATUS_ALIASES = {
    PipelineRunStatus.queued: "pending",
    PipelineRunStatus.running: "running",
    PipelineRunStatus.succeeded: "success",
    PipelineRunStatus.failed: "failed",
    PipelineRunStatus.partial: "partial_success",
}

STEP_STATUS_ALIASES = {
    PipelineStepStatus.pending: "pending",
    PipelineStepStatus.running: "running",
    PipelineStepStatus.succeeded: "success",
    PipelineStepStatus.failed: "failed",
    PipelineStepStatus.skipped: "skipped",
}


def create_run(db: Session, *, target_type: str, target_id=None, metadata: dict | None = None) -> ScoringRun:
    run = ScoringRun(
        target_type=target_type,
        target_id=target_id,
        status=PipelineRunStatus.running,
        started_at=datetime.utcnow(),
        scoring_metadata=metadata,
    )
    db.add(run)
    db.flush()
    return run


def add_step(
    db: Session,
    run: ScoringRun,
    *,
    step_name: str,
    status: PipelineStepStatus = PipelineStepStatus.succeeded,
    items_processed: int = 0,
    error_message: str | None = None,
    metadata: dict | None = None,
) -> ScoringRunStep:
    step = ScoringRunStep(
        scoring_run_id=run.id,
        step_name=step_name,
        status=status,
        started_at=datetime.utcnow(),
        finished_at=datetime.utcnow(),
        items_processed=items_processed,
        error_message=error_message,
        step_metadata=metadata,
    )
    db.add(step)
    return step


def finish_run(
    db: Session,
    run: ScoringRun,
    *,
    status: PipelineRunStatus,
    claims_scored: int = 0,
    events_updated: int = 0,
    error_message: str | None = None,
) -> ScoringRun:
    run.status = status
    run.finished_at = datetime.utcnow()
    run.claims_scored = claims_scored
    run.events_updated = events_updated
    run.error_message = error_message
    db.add(run)
    return run
