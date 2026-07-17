from sqlalchemy.orm import Session

from app.models import GraphBuildRun, TopicRun
from app.services.topic_intelligence import topic_run_service


def run_topic_graph_build(db: Session, topic_run: TopicRun) -> GraphBuildRun | None:
    """Build the Evidence Graph and topic graph projection from structured records."""
    return topic_run_service._run_graph(db, topic_run)
