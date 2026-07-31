from decimal import Decimal
from uuid import UUID

from sqlalchemy.orm import Session

from app.models import (
    Claim,
    CommunitySignal,
    Entity,
    Event,
    Evidence,
    EvidenceGap,
    EvidenceIndependenceGroup,
    GraphNode,
    GraphNodeType,
    Source,
    SourceRegistry,
    TimelineItem,
)


def json_safe(value):
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, UUID):
        return str(value)
    if hasattr(value, "value"):
        return value.value
    if isinstance(value, list):
        return [json_safe(item) for item in value]
    if isinstance(value, dict):
        return {key: json_safe(item) for key, item in value.items()}
    return value


def clean_properties(properties: dict) -> dict:
    return {key: json_safe(value) for key, value in properties.items() if value is not None}


def get_node(db: Session, node_type: GraphNodeType, ref_id: UUID) -> GraphNode | None:
    return db.query(GraphNode).filter(GraphNode.node_type == node_type, GraphNode.ref_id == ref_id).one_or_none()


def get_or_create_node(
    db: Session, node_type: GraphNodeType, ref_id: UUID, label: str, properties: dict | None = None
) -> tuple[GraphNode, bool]:
    node = get_node(db, node_type, ref_id)
    payload = clean_properties(properties or {})
    if node is not None:
        node.label = label
        node.properties_json = payload
        return node, False
    node = GraphNode(node_type=node_type, ref_id=ref_id, label=label, properties_json=payload)
    db.add(node)
    db.flush()
    return node, True


def resolve_record_node(db: Session, record) -> tuple[GraphNode, bool]:
    node_type, label, properties = record_node_payload(record)
    return get_or_create_node(db, node_type, record.id, label, properties)


def record_node_payload(record) -> tuple[GraphNodeType, str, dict]:
    if isinstance(record, Event):
        return (
            GraphNodeType.event,
            record.title,
            {
                "status": record.status,
                "category": record.category,
                "confidence_score": record.confidence_score,
                "signal_score": record.signal_score,
                "first_seen_at": record.first_seen_at.isoformat() if record.first_seen_at else None,
                "last_updated_at": record.last_updated_at.isoformat() if record.last_updated_at else None,
            },
        )
    if isinstance(record, Claim):
        return (
            GraphNodeType.claim,
            record.text,
            {
                "event_id": record.event_id,
                "claim_type": record.claim_type,
                "status": record.status,
                "confidence_score": record.confidence_score,
                "evidence_count": record.evidence_count,
                "contradiction_count": record.contradiction_count,
            },
        )
    if isinstance(record, Evidence):
        return (
            GraphNodeType.evidence,
            record.evidence_text or record.url or f"Evidence {record.id}",
            {
                "claim_id": record.claim_id,
                "source_id": record.source_id,
                "raw_item_id": record.raw_item_id,
                "url": record.url,
                "support_type": record.support_type,
                "source_reliability_score": record.source_reliability_score,
            },
        )
    if isinstance(record, Source):
        return (
            GraphNodeType.source,
            record.name,
            {
                "url": record.url,
                "source_type": record.source_type,
                "reliability_score": record.reliability_score,
                "domain_expertise": record.domain_expertise,
                "country": record.country,
                "language": record.language,
            },
        )
    if isinstance(record, Entity):
        return (
            GraphNodeType.entity,
            record.name,
            {
                "entity_type": record.entity_type,
                "aliases": record.aliases,
                "description": record.description,
            },
        )
    if isinstance(record, TimelineItem):
        return (
            GraphNodeType.timeline_item,
            record.description,
            {
                "event_id": record.event_id,
                "claim_id": record.claim_id,
                "evidence_id": record.evidence_id,
                "source_id": record.source_id,
                "raw_item_id": record.raw_item_id,
                "timeline_type": record.timeline_type,
                "confidence_score": record.confidence_score,
                "happened_at": record.happened_at.isoformat() if record.happened_at else None,
            },
        )
    if isinstance(record, CommunitySignal):
        return (
            GraphNodeType.community_signal,
            record.topic,
            {
                "event_id": record.event_id,
                "source_id": record.source_id,
                "platform": record.platform,
                "volume_score": record.volume_score,
                "sentiment": record.sentiment,
                "credibility_score": record.credibility_score,
                "cannot_confirm_fact": True,
            },
        )
    if isinstance(record, EvidenceGap):
        return (
            GraphNodeType.evidence_gap,
            record.description,
            {
                "claim_id": record.claim_id,
                "gap_type": record.gap_type,
                "required_source_type": record.required_source_type,
                "required_evidence_level": record.required_evidence_level,
                "severity": record.severity,
                "status": record.status,
            },
        )
    if isinstance(record, SourceRegistry):
        return (
            GraphNodeType.source_registry,
            f"Registry for {record.source.name if record.source else record.source_id}",
            {
                "source_id": record.source_id,
                "source_type": record.source_type,
                "evidence_level": record.evidence_level,
                "can_confirm_facts": record.can_confirm_facts,
                "can_generate_signals": record.can_generate_signals,
                "requires_corroboration": record.requires_corroboration,
                "max_claim_status_allowed": record.max_claim_status_allowed,
                "confirmation_scope": record.confirmation_scope,
                "tos_risk_level": record.tos_risk_level,
            },
        )
    if isinstance(record, EvidenceIndependenceGroup):
        return (
            GraphNodeType.source_group,
            f"Source group for claim {record.claim_id}",
            {
                "claim_id": record.claim_id,
                "root_source_id": record.root_source_id,
                "evidence_ids": record.evidence_ids,
                "independent_source_count": record.independent_source_count,
                "derived_source_count": record.derived_source_count,
                "notes": record.notes,
            },
        )
    raise TypeError(f"Unsupported graph record type: {type(record)!r}")
