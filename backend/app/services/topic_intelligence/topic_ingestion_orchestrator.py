from sqlalchemy.orm import Session

from app.models import TopicRun
from app.services.topic_intelligence import topic_run_service


def run_topic_ingestion(db: Session, topic_run: TopicRun, source_ids: list[str]) -> None:
    """Run source-aware topic ingestion and bind resulting real RawItems."""
    topic_run_service._run_ingestion(db, topic_run, source_ids)
    topic_run_service._bind_topic_records(db, topic_run)
