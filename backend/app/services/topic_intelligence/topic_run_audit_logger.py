from datetime import datetime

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
            "at": datetime.utcnow().isoformat(),
        }
    )
    metadata["stages"] = stages
    topic_run.topic_metadata = metadata
