from sqlalchemy.orm import Session

from app.models import GraphRetrievalQueryType, GraphRetrievalTrace


def log_retrieval_trace(
    db: Session,
    *,
    query_type: GraphRetrievalQueryType,
    query_payload: dict,
    retrieved_node_ids: list[str],
    retrieved_edge_ids: list[str],
    evidence_ids: list[str],
    claim_ids: list[str],
    event_ids: list[str],
    source_ids: list[str],
    trace: dict,
) -> GraphRetrievalTrace:
    item = GraphRetrievalTrace(
        query_type=query_type,
        query_payload=query_payload,
        retrieved_node_ids=retrieved_node_ids,
        retrieved_edge_ids=retrieved_edge_ids,
        evidence_ids=evidence_ids,
        claim_ids=claim_ids,
        event_ids=event_ids,
        source_ids=source_ids,
        trace_json=trace,
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    return item
