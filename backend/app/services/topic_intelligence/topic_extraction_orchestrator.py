from sqlalchemy.orm import Session

from app.models import TopicRun
from app.services.topic_intelligence import topic_run_service


def run_topic_extraction(db: Session, topic_run: TopicRun) -> None:
    """Run extraction only for RawItems already bound to the TopicRun."""
    topic_run_service._run_extraction(db, topic_run)
    topic_run_service._bind_topic_records(db, topic_run)
