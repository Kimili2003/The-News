from decimal import Decimal

from sqlalchemy.orm import Session

from app.models import Evidence, GraphEdge, GraphEdgeType, GraphNode, SourceRelationship, SourceRelationshipType, SupportType
from app.services.graph.graph_node_resolver import clean_properties

DERIVED_SOURCE_RELATIONSHIPS = {
    SourceRelationshipType.same_owner,
    SourceRelationshipType.syndicated_from,
    SourceRelationshipType.cites,
    SourceRelationshipType.quotes,
    SourceRelationshipType.copies,
    SourceRelationshipType.derived_from,
    SourceRelationshipType.republished_from,
}


def get_or_create_edge(
    db: Session,
    source_node: GraphNode,
    target_node: GraphNode,
    edge_type: GraphEdgeType,
    *,
    weight: float | Decimal = 1,
    confidence: float | Decimal = 0,
    properties: dict | None = None,
) -> tuple[GraphEdge, bool]:
    edge = (
        db.query(GraphEdge)
        .filter(
            GraphEdge.source_node_id == source_node.id,
            GraphEdge.target_node_id == target_node.id,
            GraphEdge.edge_type == edge_type,
        )
        .one_or_none()
    )
    payload = clean_properties(properties or {})
    if edge is not None:
        edge.weight = Decimal(str(weight))
        edge.confidence = Decimal(str(confidence))
        edge.properties_json = payload
        return edge, False
    edge = GraphEdge(
        source_node_id=source_node.id,
        target_node_id=target_node.id,
        edge_type=edge_type,
        weight=Decimal(str(weight)),
        confidence=Decimal(str(confidence)),
        properties_json=payload,
    )
    db.add(edge)
    db.flush()
    return edge, True


def claim_evidence_edge_type(evidence: Evidence) -> GraphEdgeType:
    if evidence.support_type in {SupportType.supports, SupportType.primary_evidence}:
        return GraphEdgeType.claim_supported_by_evidence
    if evidence.support_type == SupportType.contradicts:
        return GraphEdgeType.claim_contradicted_by_evidence
    if evidence.support_type == SupportType.mentions:
        return GraphEdgeType.claim_mentioned_by_evidence
    return GraphEdgeType.claim_contextualized_by_evidence


def source_relationship_edge_type(relationship: SourceRelationship) -> GraphEdgeType | None:
    if relationship.relationship_type == SourceRelationshipType.independent:
        return GraphEdgeType.source_independent_of_source
    if relationship.relationship_type in DERIVED_SOURCE_RELATIONSHIPS:
        return GraphEdgeType.source_derived_from_source
    return None
