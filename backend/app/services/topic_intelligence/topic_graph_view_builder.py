from app.api.serializers import number
from app.models import (
    Claim,
    CommunitySignal,
    Evidence,
    SourceRelationship,
    SupportType,
    TopicGraphView,
    TopicRun,
)
from app.services.data_origin_guard import claim_lineage_allowed, evidence_lineage_allowed


def build_graph_view(topic_run: TopicRun, *, graph_build_run_id=None) -> TopicGraphView:
    nodes: dict[str, dict] = {}
    edges: dict[str, dict] = {}

    def add_node(node_id: str, node_type: str, label: str, **kwargs) -> str:
        nodes.setdefault(node_id, {"id": node_id, "type": node_type, "label": label, **kwargs})
        return node_id

    def add_edge(edge_id: str, edge_type: str, source: str, target: str, **kwargs) -> None:
        edges.setdefault(edge_id, {"id": edge_id, "type": edge_type, "source": source, "target": target, **kwargs})

    topic_node = add_node(
        "topic",
        "topic",
        topic_run.topic,
        ref_id=str(topic_run.id),
        confidence_score=None,
        signal_score=None,
        status=topic_run.status.value,
    )

    for link in topic_run.events:
        event = link.event
        event_node = add_node(
            f"event:{event.id}",
            "event",
            event.title,
            ref_id=str(event.id),
            confidence_score=number(event.confidence_score),
            signal_score=number(event.signal_score),
            status=event.status.value,
        )
        add_edge(f"topic-event:{event.id}", "topic_has_event", topic_node, event_node, confidence=number(link.relevance_score))
        for entity_link in event.event_entities:
            entity_node = add_node(
                f"entity:{entity_link.entity_id}",
                "entity",
                entity_link.entity.name,
                ref_id=str(entity_link.entity_id),
                status=entity_link.entity.entity_type,
            )
            add_edge(f"event-entity:{event.id}:{entity_link.entity_id}", "event_involves_entity", event_node, entity_node)
        for signal in event.community_signals:
            signal_node = _community_signal_node(add_node, signal)
            add_edge(
                f"event-signal:{event.id}:{signal.id}",
                "event_has_community_signal",
                event_node,
                signal_node,
                confidence=number(signal.credibility_score),
                support_type="community_signal",
            )

    for link in topic_run.claims:
        claim: Claim = link.claim
        if not claim_lineage_allowed(claim):
            continue
        claim_node = add_node(
            f"claim:{claim.id}",
            "claim",
            claim.text,
            ref_id=str(claim.id),
            confidence_score=number(claim.confidence_score),
            signal_score=None,
            status=claim.status.value,
        )
        add_edge(f"topic-claim:{claim.id}", "topic_has_claim", topic_node, claim_node, confidence=number(link.relevance_score))
        event_node = add_node(
            f"event:{claim.event.id}",
            "event",
            claim.event.title,
            ref_id=str(claim.event_id),
            confidence_score=number(claim.event.confidence_score),
            signal_score=number(claim.event.signal_score),
            status=claim.event.status.value,
        )
        add_edge(
            f"event-claim:{claim.event_id}:{claim.id}", "event_has_claim", event_node, claim_node, confidence=number(claim.confidence_score)
        )
        for evidence in claim.evidence_items:
            if not evidence_lineage_allowed(evidence):
                continue
            evidence_node = _evidence_node(add_node, evidence)
            edge_type = {
                SupportType.supports: "claim_supported_by_evidence",
                SupportType.primary_evidence: "claim_supported_by_evidence",
                SupportType.contradicts: "claim_contradicted_by_evidence",
                SupportType.mentions: "claim_mentioned_by_evidence",
            }.get(evidence.support_type, "claim_contextualized_by_evidence")
            add_edge(
                f"claim-evidence:{claim.id}:{evidence.id}",
                edge_type,
                claim_node,
                evidence_node,
                support_type=evidence.support_type.value,
                confidence=number(evidence.source_reliability_score),
            )
            source_node = _source_node(add_node, evidence.source)
            add_edge(
                f"evidence-source:{evidence.id}:{evidence.source_id}",
                "evidence_from_source",
                evidence_node,
                source_node,
                confidence=number(evidence.source_reliability_score),
            )
        # Cap evidence_gaps shown in the graph view per claim. The full set
        # remains accessible via the report and via the DB; we only sample for
        # the visualization so the force layout stays interactive (1000+ gap
        # nodes locks up the browser).
        for gap in list(claim.evidence_gaps)[:2]:
            gap_node = add_node(
                f"evidence_gap:{gap.id}",
                "evidence_gap",
                gap.description,
                ref_id=str(gap.id),
                status=gap.status.value,
                severity=gap.severity.value,
            )
            add_edge(f"claim-gap:{claim.id}:{gap.id}", "claim_has_evidence_gap", claim_node, gap_node)
        for entity_link in claim.claim_entities:
            entity_node = add_node(
                f"entity:{entity_link.entity_id}",
                "entity",
                entity_link.entity.name,
                ref_id=str(entity_link.entity_id),
                status=entity_link.entity.entity_type,
            )
            add_edge(f"claim-entity:{claim.id}:{entity_link.entity_id}", "claim_mentions_entity", claim_node, entity_node)

    source_ids = {node["ref_id"] for node in nodes.values() if node["type"] == "source"}
    session = getattr(topic_run, "_sa_instance_state").session
    for relationship in session.query(SourceRelationship).all():
        if str(relationship.source_id) in source_ids and str(relationship.related_source_id) in source_ids:
            add_edge(
                f"source-source:{relationship.id}",
                "source_related_to_source",
                f"source:{relationship.source_id}",
                f"source:{relationship.related_source_id}",
                support_type=relationship.relationship_type.value,
                confidence=number(relationship.confidence_score),
            )

    existing = topic_run.graph_view
    if existing is None:
        existing = TopicGraphView(topic_run_id=topic_run.id)
    existing.graph_build_run_id = graph_build_run_id
    existing.nodes_json = list(nodes.values())
    existing.edges_json = list(edges.values())
    existing.layout_json = {"layout": "frontend-force-or-radial", "source": "structured_topic_records"}
    topic_run.graph_nodes_count = len(existing.nodes_json)
    topic_run.graph_edges_count = len(existing.edges_json)
    return existing


def _evidence_node(add_node, evidence: Evidence) -> str:
    return add_node(
        f"evidence:{evidence.id}",
        "evidence",
        (evidence.evidence_text or "Evidence")[:120],
        ref_id=str(evidence.id),
        confidence_score=number(evidence.source_reliability_score),
        signal_score=None,
        status=evidence.support_type.value,
        url=evidence.url,
    )


def _source_node(add_node, source) -> str:
    registry = source.registry
    return add_node(
        f"source:{source.id}",
        "source",
        source.name,
        ref_id=str(source.id),
        confidence_score=number(source.reliability_score),
        signal_score=None,
        status=source.source_type.value,
        canConfirmFacts=bool(registry.can_confirm_facts) if registry else False,
    )


def _community_signal_node(add_node, signal: CommunitySignal) -> str:
    return add_node(
        f"community_signal:{signal.id}",
        "community_signal",
        signal.topic or signal.platform.value,
        ref_id=str(signal.id),
        confidence_score=None,
        signal_score=number(signal.volume_score),
        status="signal_only",
    )
