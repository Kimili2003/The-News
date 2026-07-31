from sqlalchemy.orm import Session

from app.core.time import utc_now
from app.models import ExtractionRun, ExtractionRunStep, PipelineRunStatus, PipelineStepStatus


def start_run(run: ExtractionRun) -> None:
    run.status = PipelineRunStatus.running
    run.started_at = utc_now()


def finish_run(run: ExtractionRun) -> None:
    run.finished_at = utc_now()
    if run.error_count:
        run.status = PipelineRunStatus.partial if run.output_count else PipelineRunStatus.failed
    else:
        run.status = PipelineRunStatus.succeeded


def log_step(
    db: Session,
    run: ExtractionRun,
    *,
    step_name: str,
    status: PipelineStepStatus,
    input_count: int = 0,
    output_count: int = 0,
    error_count: int = 0,
    message: str | None = None,
    details: dict | None = None,
) -> ExtractionRunStep:
    step = ExtractionRunStep(
        run_id=run.id,
        step_name=step_name,
        status=status,
        input_count=input_count,
        output_count=output_count,
        error_count=error_count,
        message=message,
        details=details,
        started_at=utc_now(),
        finished_at=utc_now(),
    )
    db.add(step)
    run.output_count += output_count
    run.error_count += error_count
    return step
