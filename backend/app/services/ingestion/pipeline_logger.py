from datetime import datetime

from sqlalchemy.orm import Session

from app.models import PipelineJobType, PipelineRun, PipelineRunStatus, PipelineStepLog, PipelineStepStatus


def create_run(db: Session, *, parameters: dict | None = None) -> PipelineRun:
    run = PipelineRun(job_type=PipelineJobType.fetch_sources, status=PipelineRunStatus.queued, parameters=parameters or {})
    db.add(run)
    db.flush()
    return run


def start_run(db: Session, run: PipelineRun, *, source_count: int) -> None:
    run.status = PipelineRunStatus.running
    run.started_at = datetime.utcnow()
    run.source_count = source_count
    db.flush()


def finish_run(db: Session, run: PipelineRun) -> None:
    run.finished_at = datetime.utcnow()
    if run.failed_count and (run.inserted_count or run.duplicate_count or run.skipped_count):
        run.status = PipelineRunStatus.partial
    elif run.failed_count:
        run.status = PipelineRunStatus.failed
    else:
        run.status = PipelineRunStatus.succeeded
    db.flush()


def log_step(
    db: Session,
    run: PipelineRun,
    *,
    step_name: str,
    status: PipelineStepStatus,
    source_id: object | None = None,
    input_count: int = 0,
    output_count: int = 0,
    error_count: int = 0,
    message: str | None = None,
    details: dict | None = None,
) -> PipelineStepLog:
    now = datetime.utcnow()
    step = PipelineStepLog(
        run_id=run.id,
        step_name=step_name,
        status=status,
        source_id=source_id,
        input_count=input_count,
        output_count=output_count,
        error_count=error_count,
        message=message,
        details=details,
        started_at=now,
        finished_at=now,
    )
    db.add(step)
    db.flush()
    return step
