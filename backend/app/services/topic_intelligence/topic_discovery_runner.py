from sqlalchemy.orm import Session

from app.models import TopicRun
from app.services.topic_intelligence import topic_run_service


def run_topic_discovery(db: Session, topic_run: TopicRun) -> None:
    """Bind persisted, policy-allowed structured records that match the TopicRun query plan."""
    topic_run_service._bind_topic_records(db, topic_run)
