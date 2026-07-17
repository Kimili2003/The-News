from sqlalchemy.orm import Session

from app.models import TopicRun
from app.services.topic_intelligence import topic_run_service


def run_topic_scoring(db: Session, topic_run: TopicRun) -> None:
    """Recompute scores for TopicRun-bound Events while preserving score semantics."""
    topic_run_service._run_scoring(db, topic_run)
