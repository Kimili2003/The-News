from sqlalchemy.orm import Session

from app.models import TopicRun
from app.services.topic_intelligence import topic_run_service


def run_topic_clustering(db: Session, topic_run: TopicRun) -> None:
    """Run clustering and refresh TopicRun event/claim bindings from structured records."""
    topic_run_service._run_clustering(db, topic_run)
    topic_run_service._bind_topic_records(db, topic_run)
