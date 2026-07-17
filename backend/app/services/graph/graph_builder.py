from datetime import datetime

from sqlalchemy.orm import Session

from app.models import (
    Claim,
    CommunitySignal,
    Entity,
    Event,
    Evidence,
    EvidenceGap,
    EvidenceIndependenceGroup,
    GraphBuildRun,
    GraphEdgeType,
    GraphNodeType,
    PipelineRunStatus,
    Source,
    SourceRegistry,
    SourceRelationship,
    SourceRelationshipType,
    SupportType,
    TimelineItem,
)
from app.services.clustering.related_event_detector import related_events
from app.services.data_origin_guard import claim_lineage_allowed, event_lineage_allowed, evidence_lineage_allowed
from app.services.graph.graph_edge_builder import claim_evidence_edge_type, get_or_create_edge, source_relationship_edge_type
from app.services.graph.graph_node_resolver import get_node, resolve_record_node


def build_graph(db: Session) -> GraphBuildRun:
    run = GraphBuildRun(status=PipelineRunStatus.running, started_at=datetime.utcnow(), build_metadata={"scope": "structured_records"})
    db.add(run)
    db.flush()
    nodes_created = 0
    edges_created = 0
    try:
        nodes_created += _build_nodes(db)
        edges_created += _build_edges(db)
        run.status = PipelineRunStatus.succeeded
        run.nodes_created = nodes_created
        run.edges_created = edges_created
        run.finished_at = datetime.utcnow()
        db.commit()
    except Exception as exc:
        run.status = PipelineRunStatus.failed
        run.error_message = str(exc)
        run.finished_at = datetime.utcnow()
        db.commit()
        raise
    db.refresh(run)
    return run


def _build_nodes(db: Session) -> int:
    created = 0
    for record in db.query(Event).all():
        if event_lineage_allowed(record):
            _, was_created = resolve_record_node(db, record)
            created += 1 if was_created else 0
    for record in db.query(Claim).all():
        if claim_lineage_allowed(record):
            _, was_created = resolve_record_node(db, record)
            created += 1 if was_created else 0
    for record in db.query(Evidence).all():
        if evidence_lineage_allowed(record):
            _, was_created = resolve_record_node(db, record)
            created += 1 if was_created else 0
    for model in [Source, Entity, SourceRegistry, EvidenceIndependenceGroup]:
        for record in db.query(model).all():
            _, was_created = resolve_record_node(db, record)
            if was_created:
                created += 1
    for record in db.query(TimelineItem).all():
        if record.event and event_lineage_allowed(record.event):
            _, was_created = resolve_record_node(db, record)
            created += 1 if was_created else 0
    for record in db.query(CommunitySignal).all():
        if record.event is None or event_lineage_allowed(record.event):
            _, was_created = resolve_record_node(db, record)
            created += 1 if was_created else 0
    for record in db.query(EvidenceGap).all():
        if record.claim and claim_lineage_allowed(record.claim):
            _, was_created = resolve_record_node(db, record)
            created += 1 if was_created else 0
    return created


def _build_edges(db: Session) -> int:
    created = 0
    created += _build_claim_event_edges(db)
    created += _build_claim_evidence_edges(db)
    created += _build_evidence_source_edges(db)
    created += _build_entity_edges(db)
    created += _build_timeline_edges(db)
    created += _build_community_signal_edges(db)
    created += _build_evidence_gap_edges(db)
    created += _build_source_registry_edges(db)
    created += _build_source_relationship_edges(db)
    created += _build_related_event_edges(db)
    return created


def _add_edge(db: Session, source_type: GraphNodeType, source_id, target_type: GraphNodeType, target_id, edge_type: GraphEdgeType, **kwargs) -> int:
    source_node = get_node(db, source_type, source_id)
    target_node = get_node(db, target_type, target_id)
    if source_node is None or target_node is None:
        return 0
    _, was_created = get_or_create_edge(db, source_node, target_node, edge_type, **kwargs)
    return 1 if was_created else 0


def _build_claim_event_edges(db: Session) -> int:
    created = 0
    for claim in db.query(Claim).all():
        if not claim_lineage_allowed(claim):
            continue
        created += _add_edge(
            db,
            GraphNodeType.claim,
            claim.id,
            GraphNodeType.event,
            claim.event_id,
            GraphEdgeType.claim_belongs_to_event,
            confidence=claim.confidence_score,
            properties={"relationship_source": "claims.event_id"},
        )
        created += _add_edge(
            db,
            GraphNodeType.event,
            claim.event_id,
            GraphNodeType.claim,
            claim.id,
            GraphEdgeType.event_has_claim,
            confidence=claim.confidence_score,
            properties={"relationship_source": "claims.event_id"},
        )
    return created


def _build_claim_evidence_edges(db: Session) -> int:
    created = 0
    for evidence in db.query(Evidence).all():
        if not evidence_lineage_allowed(evidence):
            continue
        edge_type = claim_evidence_edge_type(evidence)
        confirms_fact = evidence.support_type in {SupportType.supports, SupportType.primary_evidence}
        created += _add_edge(
            db,
            GraphNodeType.claim,
            evidence.claim_id,
            GraphNodeType.evidence,
            evidence.id,
            edge_type,
            weight=1 if confirms_fact else 0.5,
            confidence=evidence.source_reliability_score,
            properties={
                "relationship_source": "evidence.support_type",
                "support_type": evidence.support_type,
                "raw_item_id": evidence.raw_item_id,
                "can_support_claim": confirms_fact,
            },
        )
    return created


def _build_evidence_source_edges(db: Session) -> int:
    created = 0
    for evidence in db.query(Evidence).all():
        if not evidence_lineage_allowed(evidence):
            continue
        created += _add_edge(
            db,
            GraphNodeType.evidence,
            evidence.id,
            GraphNodeType.source,
            evidence.source_id,
            GraphEdgeType.evidence_from_source,
            confidence=evidence.source_reliability_score,
            properties={"relationship_source": "evidence.source_id", "url": evidence.url, "raw_item_id": evidence.raw_item_id},
        )
    return created


def _build_entity_edges(db: Session) -> int:
    created = 0
    for event in db.query(Event).all():
        if not event_lineage_allowed(event):
            continue
        for link in event.event_entities:
            created += _add_edge(
                db,
                GraphNodeType.event,
                event.id,
                GraphNodeType.entity,
                link.entity_id,
                GraphEdgeType.event_involves_entity,
                confidence=event.confidence_score,
                properties={"relationship_source": "event_entities", "role": link.role},
            )
    for claim in db.query(Claim).all():
        if not claim_lineage_allowed(claim):
            continue
        for link in claim.claim_entities:
            created += _add_edge(
                db,
                GraphNodeType.claim,
                claim.id,
                GraphNodeType.entity,
                link.entity_id,
                GraphEdgeType.claim_mentions_entity,
                confidence=claim.confidence_score,
                properties={"relationship_source": "claim_entities", "role": link.role},
            )
    return created


def _build_timeline_edges(db: Session) -> int:
    created = 0
    for item in db.query(TimelineItem).all():
        if item.event and not event_lineage_allowed(item.event):
            continue
        created += _add_edge(
            db,
            GraphNodeType.event,
            item.event_id,
            GraphNodeType.timeline_item,
            item.id,
            GraphEdgeType.event_has_timeline_item,
            confidence=item.confidence_score,
            properties={"relationship_source": "timeline_items.event_id", "timeline_type": item.timeline_type},
        )
    return created


def _build_community_signal_edges(db: Session) -> int:
    created = 0
    for signal in db.query(CommunitySignal).filter(CommunitySignal.event_id.isnot(None)).all():
        if signal.event and not event_lineage_allowed(signal.event):
            continue
        created += _add_edge(
            db,
            GraphNodeType.event,
            signal.event_id,
            GraphNodeType.community_signal,
            signal.id,
            GraphEdgeType.event_has_community_signal,
            weight=0.25,
            confidence=signal.credibility_score,
            properties={"relationship_source": "community_signals.event_id", "cannot_confirm_fact": True},
        )
    return created


def _build_evidence_gap_edges(db: Session) -> int:
    created = 0
    for gap in db.query(EvidenceGap).all():
        if gap.claim and not claim_lineage_allowed(gap.claim):
            continue
        created += _add_edge(
            db,
            GraphNodeType.claim,
            gap.claim_id,
            GraphNodeType.evidence_gap,
            gap.id,
            GraphEdgeType.claim_has_evidence_gap,
            weight=0,
            confidence=0,
            properties={"relationship_source": "evidence_gaps.claim_id", "gap_type": gap.gap_type, "severity": gap.severity},
        )
    return created


def _build_source_registry_edges(db: Session) -> int:
    created = 0
    for registry in db.query(SourceRegistry).all():
        created += _add_edge(
            db,
            GraphNodeType.source,
            registry.source_id,
            GraphNodeType.source_registry,
            registry.id,
            GraphEdgeType.source_has_registry,
            confidence=registry.reliability_prior,
            properties={
                "relationship_source": "source_registry.source_id",
                "can_confirm_facts": registry.can_confirm_facts,
                "can_generate_signals": registry.can_generate_signals,
                "requires_corroboration": registry.requires_corroboration,
            },
        )
    return created


def _build_source_relationship_edges(db: Session) -> int:
    created = 0
    for relationship in db.query(SourceRelationship).all():
        edge_type = source_relationship_edge_type(relationship)
        if edge_type is None:
            continue
        target_id = relationship.related_source_id
        if relationship.relationship_type != SourceRelationshipType.independent:
            target_id = relationship.root_source_id or relationship.related_source_id
        created += _add_edge(
            db,
            GraphNodeType.source,
            relationship.source_id,
            GraphNodeType.source,
            target_id,
            edge_type,
            weight=1 if edge_type == GraphEdgeType.source_independent_of_source else 0.5,
            confidence=relationship.confidence_score,
            properties={
                "relationship_source": "source_relationships",
                "relationship_id": relationship.id,
                "relationship_type": relationship.relationship_type,
                "related_source_id": relationship.related_source_id,
                "root_source_id": relationship.root_source_id,
                "notes": relationship.notes,
            },
        )
    return created


def _build_related_event_edges(db: Session) -> int:
    created = 0
    for event in db.query(Event).all():
        for related in related_events(db, event, limit=20):
            created += _add_edge(
                db,
                GraphNodeType.event,
                event.id,
                GraphNodeType.event,
                related["id"],
                GraphEdgeType.event_related_to_event,
                weight=0.5,
                confidence=min(float(event.confidence_score), related["confidenceScore"]),
                properties={"relationship_source": "step8a_related_event_detector", "shared_entities": related["sharedEntities"]},
            )
    return created
