from uuid import UUID

from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.models import GraphEdge, GraphEdgeType, GraphNode, GraphNodeType
from app.services.graph.graph_node_resolver import json_safe


def node_payload(node: GraphNode) -> dict:
    return {
        "id": node.id,
        "nodeType": node.node_type,
        "refId": node.ref_id,
        "label": node.label,
        "properties": node.properties_json or {},
        "createdAt": node.created_at,
        "updatedAt": node.updated_at,
    }


def edge_payload(edge: GraphEdge) -> dict:
    return {
        "id": edge.id,
        "sourceNodeId": edge.source_node_id,
        "targetNodeId": edge.target_node_id,
        "edgeType": edge.edge_type,
        "weight": float(edge.weight),
        "confidence": float(edge.confidence),
        "properties": edge.properties_json or {},
        "createdAt": edge.created_at,
        "updatedAt": edge.updated_at,
    }


def trace_payload(trace) -> dict:
    return {
        "id": trace.id,
        "queryType": trace.query_type,
        "queryPayload": trace.query_payload,
        "retrievedNodeIds": trace.retrieved_node_ids,
        "retrievedEdgeIds": trace.retrieved_edge_ids,
        "evidenceIds": trace.evidence_ids,
        "claimIds": trace.claim_ids,
        "eventIds": trace.event_ids,
        "sourceIds": trace.source_ids,
        "trace": trace.trace_json,
        "createdAt": trace.created_at,
    }


def node_by_ref(db: Session, node_type: GraphNodeType, ref_id: UUID) -> GraphNode | None:
    return db.query(GraphNode).filter(GraphNode.node_type == node_type, GraphNode.ref_id == ref_id).one_or_none()


def neighborhood(
    db: Session, node: GraphNode, *, depth: int = 1, edge_types: set[GraphEdgeType] | None = None
) -> tuple[list[GraphNode], list[GraphEdge]]:
    seen_node_ids = {node.id}
    frontier = {node.id}
    edges: dict[UUID, GraphEdge] = {}
    for _ in range(max(depth, 1)):
        query = db.query(GraphEdge).filter(or_(GraphEdge.source_node_id.in_(frontier), GraphEdge.target_node_id.in_(frontier)))
        if edge_types:
            query = query.filter(GraphEdge.edge_type.in_(edge_types))
        next_frontier = set()
        for edge in query.all():
            edges[edge.id] = edge
            for node_id in [edge.source_node_id, edge.target_node_id]:
                if node_id not in seen_node_ids:
                    seen_node_ids.add(node_id)
                    next_frontier.add(node_id)
        frontier = next_frontier
        if not frontier:
            break
    nodes = db.query(GraphNode).filter(GraphNode.id.in_(seen_node_ids)).all()
    return nodes, list(edges.values())


def claim_evidence_path_edges(
    db: Session, claim_node: GraphNode, edge_types: set[GraphEdgeType] | None = None
) -> list[tuple[GraphEdge, GraphNode, list[GraphEdge], list[GraphNode]]]:
    query = db.query(GraphEdge).filter(GraphEdge.source_node_id == claim_node.id)
    if edge_types:
        query = query.filter(GraphEdge.edge_type.in_(edge_types))
    paths = []
    for claim_edge in query.all():
        evidence_node = claim_edge.target_node
        if evidence_node.node_type != GraphNodeType.evidence:
            continue
        source_edges = (
            db.query(GraphEdge)
            .filter(
                GraphEdge.source_node_id == evidence_node.id,
                GraphEdge.edge_type == GraphEdgeType.evidence_from_source,
            )
            .all()
        )
        source_nodes = [edge.target_node for edge in source_edges]
        registry_edges = []
        if source_nodes:
            registry_edges = (
                db.query(GraphEdge)
                .filter(
                    GraphEdge.source_node_id.in_([node.id for node in source_nodes]),
                    GraphEdge.edge_type == GraphEdgeType.source_has_registry,
                )
                .all()
            )
        registry_nodes = [edge.target_node for edge in registry_edges]
        paths.append((claim_edge, evidence_node, source_edges + registry_edges, source_nodes + registry_nodes))
    return paths


def unique_nodes_edges(nodes: list[GraphNode], edges: list[GraphEdge]) -> tuple[list[GraphNode], list[GraphEdge]]:
    node_map = {node.id: node for node in nodes}
    edge_map = {edge.id: edge for edge in edges}
    return list(node_map.values()), list(edge_map.values())


def ids_for_trace(nodes: list[GraphNode], edges: list[GraphEdge]) -> dict[str, list[str]]:
    evidence_ids = [str(node.ref_id) for node in nodes if node.node_type == GraphNodeType.evidence]
    claim_ids = [str(node.ref_id) for node in nodes if node.node_type == GraphNodeType.claim]
    event_ids = [str(node.ref_id) for node in nodes if node.node_type == GraphNodeType.event]
    source_ids = [str(node.ref_id) for node in nodes if node.node_type == GraphNodeType.source]
    return {
        "retrieved_node_ids": [str(node.id) for node in nodes],
        "retrieved_edge_ids": [str(edge.id) for edge in edges],
        "evidence_ids": evidence_ids,
        "claim_ids": claim_ids,
        "event_ids": event_ids,
        "source_ids": source_ids,
    }


def path_payload(path_edges: list[GraphEdge], path_nodes: list[GraphNode], *, label: str) -> dict:
    return {
        "label": label,
        "nodeIds": [json_safe(node.id) for node in path_nodes],
        "edgeIds": [json_safe(edge.id) for edge in path_edges],
        "nodes": [node_payload(node) for node in path_nodes],
        "edges": [edge_payload(edge) for edge in path_edges],
    }
