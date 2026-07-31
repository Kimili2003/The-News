from uuid import UUID

from sqlalchemy.orm import Session

from app.models import Claim, Event, GraphEdge, GraphEdgeType, GraphNode, GraphNodeType, GraphRetrievalQueryType, Source
from app.services.data_origin_guard import claim_lineage_allowed, event_lineage_allowed
from app.services.graph.graph_trace_logger import log_retrieval_trace
from app.services.graph.graph_traversal import (
    claim_evidence_path_edges,
    edge_payload,
    ids_for_trace,
    neighborhood,
    node_by_ref,
    node_payload,
    path_payload,
    unique_nodes_edges,
)

SUPPORT_EDGE_TYPES = {GraphEdgeType.claim_supported_by_evidence}
CONTRADICTION_EDGE_TYPES = {GraphEdgeType.claim_contradicted_by_evidence}


def retrieve(db: Session, query_type: GraphRetrievalQueryType, payload: dict) -> dict:
    if query_type == GraphRetrievalQueryType.claim_support_check:
        return _claim_support_check(db, query_type, payload)
    if query_type == GraphRetrievalQueryType.contradiction_check:
        return _contradiction_check(db, query_type, payload)
    if query_type == GraphRetrievalQueryType.source_comparison:
        return _source_comparison(db, query_type, payload)
    if query_type == GraphRetrievalQueryType.related_event_lookup:
        return _related_event_lookup(db, query_type, payload)
    if query_type == GraphRetrievalQueryType.entity_event_history:
        return _entity_event_history(db, query_type, payload)
    if query_type == GraphRetrievalQueryType.evidence_gap_explanation:
        return _evidence_gap_explanation(db, query_type, payload)
    if query_type == GraphRetrievalQueryType.community_signal_trace:
        return _community_signal_trace(db, query_type, payload)
    raise ValueError(f"Unsupported graph retrieval query type: {query_type}")


def _uuid(payload: dict, key: str) -> UUID | None:
    value = payload.get(key)
    if not value:
        return None
    return value if isinstance(value, UUID) else UUID(str(value))


def _claim_node(db: Session, payload: dict) -> GraphNode | None:
    claim_id = _uuid(payload, "claimId") or _uuid(payload, "claim_id")
    claim = db.get(Claim, claim_id) if claim_id else None
    if claim is not None and not claim_lineage_allowed(claim):
        return None
    return node_by_ref(db, GraphNodeType.claim, claim_id) if claim_id else None


def _event_node(db: Session, payload: dict) -> GraphNode | None:
    event_id = _uuid(payload, "eventId") or _uuid(payload, "event_id")
    event = db.get(Event, event_id) if event_id else None
    if event is not None and not event_lineage_allowed(event):
        return None
    return node_by_ref(db, GraphNodeType.event, event_id) if event_id else None


def _finalize(
    db: Session,
    query_type: GraphRetrievalQueryType,
    payload: dict,
    nodes: list[GraphNode],
    edges: list[GraphEdge],
    *,
    evidence_paths: list[dict] | None = None,
    source_paths: list[dict] | None = None,
    limitations: list[str] | None = None,
    trace_steps: list[str] | None = None,
) -> dict:
    nodes, edges = unique_nodes_edges(nodes, edges)
    trace_ids = ids_for_trace(nodes, edges)
    trace = log_retrieval_trace(
        db,
        query_type=query_type,
        query_payload=payload,
        trace={
            "steps": trace_steps or [],
            "limitations": limitations or [],
            "node_count": len(nodes),
            "edge_count": len(edges),
        },
        **trace_ids,
    )
    return {
        "queryType": query_type,
        "queryPayload": payload,
        "nodes": [node_payload(node) for node in nodes],
        "edges": [edge_payload(edge) for edge in edges],
        "evidencePaths": evidence_paths or [],
        "sourcePaths": source_paths or [],
        "limitations": limitations or [],
        "traceId": trace.id,
    }


def _claim_support_check(db: Session, query_type: GraphRetrievalQueryType, payload: dict) -> dict:
    claim_node = _claim_node(db, payload)
    if claim_node is None:
        return _finalize(db, query_type, payload, [], [], limitations=["No graph claim node exists for the requested claim."])
    nodes = [claim_node]
    edges: list[GraphEdge] = []
    evidence_paths = []
    source_paths = []
    for claim_edge, evidence_node, downstream_edges, downstream_nodes in claim_evidence_path_edges(db, claim_node, SUPPORT_EDGE_TYPES):
        path_nodes = [claim_node, evidence_node] + downstream_nodes
        path_edges = [claim_edge] + downstream_edges
        nodes.extend(path_nodes)
        edges.extend(path_edges)
        evidence_paths.append(path_payload(path_edges, path_nodes, label="supporting_evidence_path"))
        source_paths.append(path_payload(downstream_edges, [evidence_node] + downstream_nodes, label="evidence_source_registry_path"))
    limitations = []
    if not evidence_paths:
        limitations.append("No stored support or primary_evidence path exists for this claim.")
    return _finalize(
        db,
        query_type,
        payload,
        nodes,
        edges,
        evidence_paths=evidence_paths,
        source_paths=source_paths,
        limitations=limitations,
        trace_steps=["claim->supporting evidence->source->registry"],
    )


def _contradiction_check(db: Session, query_type: GraphRetrievalQueryType, payload: dict) -> dict:
    nodes: list[GraphNode] = []
    edges: list[GraphEdge] = []
    evidence_paths = []
    claim_nodes = []
    claim_node = _claim_node(db, payload)
    if claim_node is not None:
        claim_nodes = [claim_node]
    else:
        event_node = _event_node(db, payload)
        if event_node is not None:
            event_edges = (
                db.query(GraphEdge)
                .filter(GraphEdge.source_node_id == event_node.id, GraphEdge.edge_type == GraphEdgeType.event_has_claim)
                .all()
            )
            nodes.append(event_node)
            edges.extend(event_edges)
            claim_nodes = [edge.target_node for edge in event_edges]
    for item in claim_nodes:
        nodes.append(item)
        for claim_edge, evidence_node, downstream_edges, downstream_nodes in claim_evidence_path_edges(db, item, CONTRADICTION_EDGE_TYPES):
            path_nodes = [item, evidence_node] + downstream_nodes
            path_edges = [claim_edge] + downstream_edges
            nodes.extend(path_nodes)
            edges.extend(path_edges)
            evidence_paths.append(path_payload(path_edges, path_nodes, label="contradicting_evidence_path"))
    limitations = [] if evidence_paths else ["No stored contradiction evidence path exists for this graph query."]
    return _finalize(
        db,
        query_type,
        payload,
        nodes,
        edges,
        evidence_paths=evidence_paths,
        limitations=limitations,
        trace_steps=["claim/event->contradicting evidence->source"],
    )


def _source_comparison(db: Session, query_type: GraphRetrievalQueryType, payload: dict) -> dict:
    source_ids = payload.get("sourceIds") or payload.get("source_ids") or []
    source_nodes = []
    for source_id in source_ids:
        source = db.get(Source, UUID(str(source_id)))
        if source is None or source.name.startswith("[DEV SEED]"):
            continue
        if node := node_by_ref(db, GraphNodeType.source, UUID(str(source_id))):
            source_nodes.append(node)
    nodes = list(source_nodes)
    edges: list[GraphEdge] = []
    if source_nodes:
        node_ids = [node.id for node in source_nodes]
        edges = (
            db.query(GraphEdge)
            .filter(
                GraphEdge.source_node_id.in_(node_ids),
                GraphEdge.target_node_id.in_(node_ids),
                GraphEdge.edge_type.in_([GraphEdgeType.source_independent_of_source, GraphEdgeType.source_derived_from_source]),
            )
            .all()
        )
        registry_edges = (
            db.query(GraphEdge)
            .filter(GraphEdge.source_node_id.in_(node_ids), GraphEdge.edge_type == GraphEdgeType.source_has_registry)
            .all()
        )
        edges.extend(registry_edges)
        nodes.extend([edge.target_node for edge in edges])
    source_paths = [path_payload([edge], [edge.source_node, edge.target_node], label=edge.edge_type.value) for edge in edges]
    limitations = []
    if len(source_nodes) < len(source_ids):
        limitations.append("One or more requested sources do not have graph source nodes.")
    if not source_paths:
        limitations.append("No stored source relationship or registry paths were found for the requested sources.")
    return _finalize(
        db,
        query_type,
        payload,
        nodes,
        edges,
        source_paths=source_paths,
        limitations=limitations,
        trace_steps=["source->source relationship/source registry"],
    )


def _related_event_lookup(db: Session, query_type: GraphRetrievalQueryType, payload: dict) -> dict:
    event_node = _event_node(db, payload)
    if event_node is None:
        return _finalize(db, query_type, payload, [], [], limitations=["No graph event node exists for the requested event."])
    edges = (
        db.query(GraphEdge)
        .filter(GraphEdge.source_node_id == event_node.id, GraphEdge.edge_type == GraphEdgeType.event_related_to_event)
        .all()
    )
    nodes = [event_node] + [edge.target_node for edge in edges]
    limitations = [] if edges else ["No structured related-event edge exists for this event."]
    return _finalize(db, query_type, payload, nodes, edges, limitations=limitations, trace_steps=["event->related event"])


def _entity_event_history(db: Session, query_type: GraphRetrievalQueryType, payload: dict) -> dict:
    entity_id = _uuid(payload, "entityId") or _uuid(payload, "entity_id")
    entity_node = node_by_ref(db, GraphNodeType.entity, entity_id) if entity_id else None
    if entity_node is None:
        return _finalize(db, query_type, payload, [], [], limitations=["No graph entity node exists for the requested entity."])
    event_edges = (
        db.query(GraphEdge)
        .filter(GraphEdge.target_node_id == entity_node.id, GraphEdge.edge_type == GraphEdgeType.event_involves_entity)
        .all()
    )
    event_nodes = [edge.source_node for edge in event_edges]
    nodes = [entity_node] + event_nodes
    limitations = [] if event_edges else ["No event history edges are stored for this entity."]
    evidence_paths = [path_payload([edge], [edge.source_node, entity_node], label="entity_event_history_path") for edge in event_edges]
    return _finalize(
        db, query_type, payload, nodes, event_edges, evidence_paths=evidence_paths, limitations=limitations, trace_steps=["entity<-event"]
    )


def _evidence_gap_explanation(db: Session, query_type: GraphRetrievalQueryType, payload: dict) -> dict:
    claim_node = _claim_node(db, payload)
    if claim_node is None:
        return _finalize(db, query_type, payload, [], [], limitations=["No graph claim node exists for the requested claim."])
    gap_edges = (
        db.query(GraphEdge)
        .filter(GraphEdge.source_node_id == claim_node.id, GraphEdge.edge_type == GraphEdgeType.claim_has_evidence_gap)
        .all()
    )
    nodes = [claim_node] + [edge.target_node for edge in gap_edges]
    evidence_paths = [path_payload([edge], [claim_node, edge.target_node], label="evidence_gap_path") for edge in gap_edges]
    limitations = [] if gap_edges else ["No stored evidence gap path exists for this claim."]
    return _finalize(
        db,
        query_type,
        payload,
        nodes,
        gap_edges,
        evidence_paths=evidence_paths,
        limitations=limitations,
        trace_steps=["claim->evidence gap"],
    )


def _community_signal_trace(db: Session, query_type: GraphRetrievalQueryType, payload: dict) -> dict:
    event_node = _event_node(db, payload)
    if event_node is None:
        return _finalize(db, query_type, payload, [], [], limitations=["No graph event node exists for the requested event."])
    signal_edges = (
        db.query(GraphEdge)
        .filter(GraphEdge.source_node_id == event_node.id, GraphEdge.edge_type == GraphEdgeType.event_has_community_signal)
        .all()
    )
    nodes = [event_node] + [edge.target_node for edge in signal_edges]
    evidence_paths = [path_payload([edge], [event_node, edge.target_node], label="community_signal_path") for edge in signal_edges]
    limitations = ["Community signal paths cannot confirm facts."]
    if not signal_edges:
        limitations.append("No stored community signal path exists for this event.")
    return _finalize(
        db,
        query_type,
        payload,
        nodes,
        signal_edges,
        evidence_paths=evidence_paths,
        limitations=limitations,
        trace_steps=["event->community signal"],
    )


def graph_neighborhood(db: Session, node_type: GraphNodeType, ref_id: UUID, *, depth: int = 1) -> dict:
    node = node_by_ref(db, node_type, ref_id)
    if node is None:
        return {"nodes": [], "edges": [], "limitations": [f"No graph {node_type.value} node exists for the requested id."]}
    nodes, edges = neighborhood(db, node, depth=depth)
    return {"nodes": [node_payload(item) for item in nodes], "edges": [edge_payload(edge) for edge in edges], "limitations": []}
