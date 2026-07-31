from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.core.config import get_settings
from app.core.time import utc_now
from app.services.topic_intelligence import topic_run_service
from app.services.topic_intelligence.topic_graphrag_orchestrator import answer_topic_question
from app.services.topic_intelligence.topic_schemas import TopicGraphRagRequest, TopicRunCreateRequest

router = APIRouter(prefix="/topic-runs", tags=["topic-runs"])


@router.post("", status_code=status.HTTP_201_CREATED)
def create_topic_run(payload: TopicRunCreateRequest, db: Session = Depends(get_db)) -> dict:
    return topic_run_service.create_topic_run(db, payload)


@router.get("")
def list_topic_runs(
    limit: int = Query(default=20, ge=1, le=100), offset: int = Query(default=0, ge=0), db: Session = Depends(get_db)
) -> dict:
    return topic_run_service.list_topic_runs(db, limit=limit, offset=offset)


@router.get("/discovery-categories")
def list_discovery_categories() -> dict:
    from app.services.ingestion.discovery_dispatcher import list_categories

    return {
        "items": list_categories(),
        "realIngestionEnabled": get_settings().real_ingestion_enabled,
    }


@router.get("/{topic_run_id}")
def get_topic_run(topic_run_id: UUID, db: Session = Depends(get_db)) -> dict:
    return {"topicRun": topic_run_service.topic_run_payload(topic_run_service.topic_run_or_404(db, topic_run_id))}


@router.post("/{topic_run_id}/start")
def start_topic_run(topic_run_id: UUID, db: Session = Depends(get_db)) -> dict:
    return topic_run_service.start_topic_run(db, topic_run_id)


@router.post("/{topic_run_id}/crawl")
def crawl_topic_run(topic_run_id: UUID, db: Session = Depends(get_db)) -> dict:
    return topic_run_service.crawl_topic_run(db, topic_run_id)


@router.post("/{topic_run_id}/save")
def save_topic_run(topic_run_id: UUID, db: Session = Depends(get_db)) -> dict:
    """Promote an ephemeral TopicRun to a persistent record.

    Ephemeral TopicRuns are still written to the DB while the pipeline runs —
    that's how extraction / scoring / graph work — but the ``ephemeral`` flag
    in ``topic_metadata`` lets future cleanup jobs reclaim them. Saving simply
    flips the flag.
    """
    run = topic_run_service.topic_run_or_404(db, topic_run_id)
    md = dict(run.topic_metadata or {})
    md["ephemeral"] = False
    md["savedAt"] = utc_now().isoformat()
    run.topic_metadata = md
    db.commit()
    db.refresh(run)
    return {"topicRun": topic_run_service.topic_run_payload(run)}


@router.post("/{topic_run_id}/analyze")
def analyze_topic_run(topic_run_id: UUID, db: Session = Depends(get_db)) -> dict:
    return topic_run_service.analyze_topic_run(db, topic_run_id)


@router.post("/{topic_run_id}/cancel")
def cancel_topic_run(topic_run_id: UUID, db: Session = Depends(get_db)) -> dict:
    return topic_run_service.cancel_topic_run(db, topic_run_id)


@router.get("/{topic_run_id}/status")
def get_topic_run_status(topic_run_id: UUID, db: Session = Depends(get_db)) -> dict:
    return topic_run_service.topic_run_status(db, topic_run_id)


@router.get("/{topic_run_id}/raw-items")
def get_topic_run_raw_items(topic_run_id: UUID, db: Session = Depends(get_db)) -> dict:
    return topic_run_service.list_raw_items(db, topic_run_id)


@router.get("/{topic_run_id}/events")
def get_topic_run_events(topic_run_id: UUID, db: Session = Depends(get_db)) -> dict:
    return topic_run_service.list_events(db, topic_run_id)


@router.get("/{topic_run_id}/claims")
def get_topic_run_claims(topic_run_id: UUID, db: Session = Depends(get_db)) -> dict:
    return topic_run_service.list_claims(db, topic_run_id)


@router.get("/{topic_run_id}/evidence")
def get_topic_run_evidence(topic_run_id: UUID, db: Session = Depends(get_db)) -> dict:
    return topic_run_service.list_evidence(db, topic_run_id)


@router.get("/{topic_run_id}/entities")
def get_topic_run_entities(topic_run_id: UUID, db: Session = Depends(get_db)) -> dict:
    return topic_run_service.list_entities(db, topic_run_id)


@router.get("/{topic_run_id}/evidence-gaps")
def get_topic_run_evidence_gaps(topic_run_id: UUID, db: Session = Depends(get_db)) -> dict:
    return topic_run_service.list_evidence_gaps(db, topic_run_id)


@router.get("/{topic_run_id}/report")
def get_topic_report(topic_run_id: UUID, db: Session = Depends(get_db)) -> dict:
    return topic_run_service.get_report(db, topic_run_id)


@router.post("/{topic_run_id}/regenerate-report")
def regenerate_topic_report(topic_run_id: UUID, db: Session = Depends(get_db)) -> dict:
    return topic_run_service.regenerate_report(db, topic_run_id)


@router.get("/{topic_run_id}/graph")
def get_topic_graph(topic_run_id: UUID, db: Session = Depends(get_db)) -> dict:
    return topic_run_service.get_graph(db, topic_run_id)


@router.get("/{topic_run_id}/graph/paths")
def get_topic_graph_paths(topic_run_id: UUID, db: Session = Depends(get_db)) -> dict:
    return topic_run_service.get_graph_paths(db, topic_run_id)


@router.post("/{topic_run_id}/graphrag")
def post_topic_graphrag(topic_run_id: UUID, payload: TopicGraphRagRequest, db: Session = Depends(get_db)) -> dict:
    run = topic_run_service.topic_run_or_404(db, topic_run_id)
    return answer_topic_question(run, payload.question)


@router.post("/{topic_run_id}/evaluate")
def evaluate_topic_run(topic_run_id: UUID, db: Session = Depends(get_db)) -> dict:
    return topic_run_service.run_evaluation(db, topic_run_id)


@router.get("/{topic_run_id}/evaluation")
def get_topic_evaluation(topic_run_id: UUID, db: Session = Depends(get_db)) -> dict:
    return topic_run_service.get_evaluation(db, topic_run_id)
