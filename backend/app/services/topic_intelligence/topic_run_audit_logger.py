from datetime import UTC, datetime

from app.models import TopicRun


def append_audit(topic_run: TopicRun, stage: str, status: str, message: str | None = None, details: dict | None = None) -> None:
    metadata = dict(topic_run.topic_metadata or {})
    stages = list(metadata.get("stages") or [])
    stages.append(
        {
            "stage": stage,
            "status": status,
            "message": message,
            "details": details or {},
            "at": datetime.now(UTC).isoformat(),
        }
    )
    metadata["stages"] = stages
    topic_run.topic_metadata = metadata


def set_progress(
    topic_run: TopicRun,
    *,
    phase: str,
    stage: str,
    percent: int,
    message: str,
    counts: dict | None = None,
    details: dict | None = None,
) -> dict:
    """Store a compact, replace-in-place progress snapshot for polling/SSE.

    Audit entries remain the durable stage history. This snapshot is kept
    separately so frequent item-level updates do not make the JSON audit log
    grow without bound.
    """
    now = datetime.now(UTC)
    metadata = dict(topic_run.topic_metadata or {})
    previous = metadata.get("progress")
    phase_started_at = now
    if isinstance(previous, dict) and previous.get("phase") == phase:
        raw_phase_started_at = previous.get("phaseStartedAt")
        if isinstance(raw_phase_started_at, str):
            try:
                phase_started_at = datetime.fromisoformat(raw_phase_started_at)
                if phase_started_at.tzinfo is None:
                    phase_started_at = phase_started_at.replace(tzinfo=UTC)
                else:
                    phase_started_at = phase_started_at.astimezone(UTC)
            except ValueError:
                phase_started_at = now
    elapsed = max(0.0, (now - phase_started_at).total_seconds())
    progress = {
        "phase": phase,
        "stage": stage,
        "percent": max(0, min(100, int(percent))),
        "message": message,
        "elapsedSeconds": round(elapsed, 1),
        "phaseStartedAt": phase_started_at.isoformat(),
        "counts": counts or {},
        "details": details or {},
        "updatedAt": now.isoformat(),
    }
    metadata["progress"] = progress
    topic_run.topic_metadata = metadata
    return progress
