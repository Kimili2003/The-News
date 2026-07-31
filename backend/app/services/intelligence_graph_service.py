from decimal import Decimal
from uuid import UUID

from sqlalchemy import or_
from sqlalchemy.orm import Session, joinedload

from app.api.serializers import number
from app.models import Claim, DataOrigin, Entity, Event, Evidence, RawItem, Source
from app.models.enums import SupportType
from app.services.data_origin_guard import claim_lineage_allowed, event_lineage_allowed, evidence_lineage_allowed, query_without_dev_origins

MAX_EVENTS = 8
MAX_CLAIMS = 12
MAX_RAW_ITEMS = 14
MAX_SOURCES = 8


def build_goal_graph(db: Session, *, goal: str, limit: int = 20) -> dict:
    normalized_goal = goal.strip()
    pattern = f"%{normalized_goal}%"
    nodes: dict[str, dict] = {}
    edges: dict[str, dict] = {}

    def add_node(
        node_type: str,
        label: str,
        *,
        ref_id: UUID | None = None,
        description: str | None = None,
        status: str | None = None,
        score: float | Decimal | None = None,
        source_type=None,
        url: str | None = None,
        metadata: dict | None = None,
    ) -> str:
        node_id = f"{node_type}:{ref_id}" if ref_id else "goal"
        if node_id not in nodes:
            nodes[node_id] = {
                "id": node_id,
                "nodeType": node_type,
                "refId": ref_id,
                "label": label,
                "description": description,
                "status": status,
                "score": number(score) if score is not None else None,
                "sourceType": source_type,
                "url": url,
                "metadata": metadata or {},
            }
        return node_id

    def add_edge(source: str, target: str, edge_type: str, label: str, explanation: str, *, strength: float = 0.5) -> None:
        edge_id = f"{source}->{edge_type}->{target}"
        if edge_id not in edges:
            edges[edge_id] = {
                "id": edge_id,
                "source": source,
                "target": target,
                "edgeType": edge_type,
                "label": label,
                "strength": strength,
                "explanation": explanation,
            }

    goal_node = add_node(
        "goal",
        normalized_goal,
        description="User goal. The graph expands from persisted events, claims, raw items, evidence, and sources that match this goal.",
        metadata={"boundary": "No unstored GraphRAG inference is created; relationships come from persisted records."},
    )

    events = _search_events(db, pattern, limit=min(MAX_EVENTS, limit))
    claims = _search_claims(db, pattern, limit=min(MAX_CLAIMS, limit))
    raw_items = _search_raw_items(db, pattern, limit=min(MAX_RAW_ITEMS, limit))
    sources = _search_sources(db, pattern, limit=min(MAX_SOURCES, limit))

    event_ids = {event.id for event in events}
    for claim in claims:
        if claim.event and event_lineage_allowed(claim.event):
            event_ids.add(claim.event_id)
    for raw_item in raw_items:
        for link in raw_item.event_items:
            if link.event and event_lineage_allowed(link.event):
                event_ids.add(link.event_id)

    if event_ids:
        linked_events = query_without_dev_origins(db.query(Event), Event).filter(Event.id.in_(event_ids)).all()
        known = {event.id for event in events}
        events.extend([event for event in linked_events if event.id not in known])

    for event in events:
        event_node = _add_event(add_node, event)
        add_edge(
            goal_node,
            event_node,
            "goal_matches_event",
            "matches event",
            "The goal matched this event title, summary, category, or a linked claim/raw item.",
            strength=0.95,
        )
        _add_event_neighbors(add_node, add_edge, event)

    for claim in claims:
        claim_node = _add_claim(add_node, claim)
        add_edge(goal_node, claim_node, "goal_matches_claim", "matches claim", "The goal matched this stored claim text.", strength=0.9)
        _add_claim_neighbors(add_node, add_edge, claim)

    for raw_item in raw_items:
        raw_node = _add_raw_item(add_node, raw_item)
        add_edge(
            goal_node, raw_node, "goal_matches_raw_item", "matches raw item", "The goal matched a fetched raw source record.", strength=0.72
        )
        _add_raw_item_neighbors(add_node, add_edge, raw_item)

    for source in sources:
        source_node = _add_source(add_node, source)
        add_edge(
            goal_node,
            source_node,
            "goal_matches_source",
            "matches source",
            "The goal matched this source name, URL, or description.",
            strength=0.7,
        )
        _add_source_neighbors(add_node, add_edge, source)

    limitations = [
        "This is an evidence relationship graph over stored records, not autonomous GraphRAG simulation.",
        "Community/forum/social source nodes show signal context and cannot confirm facts by themselves.",
    ]
    if not events and not claims and not raw_items:
        limitations.append("No persisted event, claim, or raw item matched this goal. Fetch more sources or broaden the goal.")
    if not any(node["nodeType"] == "evidence" for node in nodes.values()):
        limitations.append("No stored evidence node was available for the matched records yet.")

    suggested_questions = _suggested_questions(nodes)
    return {
        "goal": normalized_goal,
        "summary": {
            "matchedEvents": len(events),
            "matchedClaims": len(claims),
            "matchedRawItems": len(raw_items),
            "matchedSources": len(sources),
            "relationshipCount": len(edges),
            "limitations": limitations,
        },
        "nodes": list(nodes.values()),
        "edges": list(edges.values()),
        "suggestedQuestions": suggested_questions,
    }


def _search_events(db: Session, pattern: str, *, limit: int) -> list[Event]:
    return (
        query_without_dev_origins(db.query(Event), Event)
        .filter(or_(Event.title.ilike(pattern), Event.summary.ilike(pattern), Event.category.ilike(pattern)))
        .order_by(Event.last_updated_at.desc().nullslast(), Event.created_at.desc())
        .limit(limit)
        .all()
    )


def _search_claims(db: Session, pattern: str, *, limit: int) -> list[Claim]:
    claims = (
        query_without_dev_origins(
            db.query(Claim).options(joinedload(Claim.event), joinedload(Claim.evidence_items).joinedload(Evidence.source)), Claim
        )
        .filter(Claim.text.ilike(pattern))
        .order_by(Claim.confidence_score.desc(), Claim.created_at.desc())
        .limit(limit)
        .all()
    )
    return [claim for claim in claims if claim_lineage_allowed(claim)]


def _search_raw_items(db: Session, pattern: str, *, limit: int) -> list[RawItem]:
    return (
        db.query(RawItem)
        .options(joinedload(RawItem.source), joinedload(RawItem.event_items))
        .filter(RawItem.data_origin.notin_([DataOrigin.seed, DataOrigin.fixture]))
        .filter(
            or_(
                RawItem.title.ilike(pattern), RawItem.snippet.ilike(pattern), RawItem.raw_text.ilike(pattern), RawItem.author.ilike(pattern)
            )
        )
        .order_by(RawItem.fetched_at.desc(), RawItem.created_at.desc())
        .limit(limit)
        .all()
    )


def _search_sources(db: Session, pattern: str, *, limit: int) -> list[Source]:
    candidates = (
        db.query(Source)
        .filter(or_(Source.name.ilike(pattern), Source.url.ilike(pattern), Source.description.ilike(pattern)))
        .order_by(Source.updated_at.desc(), Source.created_at.desc())
        .limit(limit * 2)
        .all()
    )
    return [source for source in candidates if _source_has_real_lineage(source)][:limit]


def _source_has_real_lineage(source: Source) -> bool:
    if (source.extra_metadata or {}).get("realDataBootstrap"):
        return True
    if any(item.data_origin not in {DataOrigin.seed, DataOrigin.fixture} for item in source.raw_items):
        return True
    return any(evidence_lineage_allowed(item) for item in source.evidence_items)


def _add_event(add_node, event: Event) -> str:
    return add_node(
        "event",
        event.title,
        ref_id=event.id,
        description=event.summary,
        status=event.status.value,
        score=event.confidence_score,
        metadata={
            "confidenceScore": number(event.confidence_score),
            "signalScore": number(event.signal_score),
            "importanceScore": number(event.importance_score),
            "claimCount": len(event.claims),
        },
    )


def _add_claim(add_node, claim: Claim) -> str:
    return add_node(
        "claim",
        claim.text,
        ref_id=claim.id,
        status=claim.status.value,
        score=claim.confidence_score,
        metadata={
            "claimType": claim.claim_type.value,
            "evidenceCount": claim.evidence_count,
            "contradictionCount": claim.contradiction_count,
        },
    )


def _add_evidence(add_node, evidence: Evidence) -> str:
    source_type = evidence.source.source_type if evidence.source else None
    return add_node(
        "evidence",
        evidence.evidence_text or evidence.url or "Evidence record",
        ref_id=evidence.id,
        description=evidence.evidence_text,
        status=evidence.support_type.value,
        score=evidence.source_reliability_score,
        source_type=source_type,
        url=evidence.url,
        metadata={"supportType": evidence.support_type.value, "sourceReliabilityScore": number(evidence.source_reliability_score)},
    )


def _add_source(add_node, source: Source) -> str:
    registry = source.registry
    return add_node(
        "source",
        source.name,
        ref_id=source.id,
        description=source.description,
        score=source.reliability_score,
        source_type=source.source_type,
        url=source.url,
        metadata={
            "canConfirmFacts": registry.can_confirm_facts if registry else None,
            "canGenerateSignals": registry.can_generate_signals if registry else None,
            "requiresCorroboration": registry.requires_corroboration if registry else None,
            "confirmationScope": registry.confirmation_scope if registry else None,
        },
    )


def _add_raw_item(add_node, raw_item: RawItem) -> str:
    return add_node(
        "raw_item",
        raw_item.title,
        ref_id=raw_item.id,
        description=raw_item.snippet or raw_item.raw_text,
        status=raw_item.review_status.value,
        source_type=raw_item.source_type,
        url=raw_item.url,
        metadata={
            "dataOrigin": raw_item.data_origin.value,
            "publishedAt": raw_item.published_at.isoformat() if raw_item.published_at else None,
            "fetchedAt": raw_item.fetched_at.isoformat() if raw_item.fetched_at else None,
            "boundary": (raw_item.ingestion_metadata or {}).get("classificationBoundary"),
        },
    )


def _add_entity(add_node, entity: Entity) -> str:
    return add_node("entity", entity.name, ref_id=entity.id, status=entity.entity_type, metadata={"entityType": entity.entity_type})


def _add_gap(add_node, gap) -> str:
    return add_node(
        "evidence_gap",
        gap.description,
        ref_id=gap.id,
        description=gap.description,
        status=gap.status.value,
        metadata={"gapType": gap.gap_type.value, "severity": gap.severity.value},
    )


def _add_event_neighbors(add_node, add_edge, event: Event) -> None:
    event_node = _add_event(add_node, event)
    for link in event.event_entities:
        entity_node = _add_entity(add_node, link.entity)
        add_edge(
            event_node,
            entity_node,
            "event_involves_entity",
            "involves",
            f"Event involves entity as {link.role or 'related entity'}.",
            strength=0.68,
        )
    for claim in event.claims[:MAX_CLAIMS]:
        if not claim_lineage_allowed(claim):
            continue
        claim_node = _add_claim(add_node, claim)
        add_edge(event_node, claim_node, "event_has_claim", "has claim", "This claim is stored under the event.", strength=0.82)
        _add_claim_neighbors(add_node, add_edge, claim)
    for event_item in event.event_items[:MAX_RAW_ITEMS]:
        if event_item.raw_item and event_item.raw_item.data_origin not in {DataOrigin.seed, DataOrigin.fixture}:
            raw_node = _add_raw_item(add_node, event_item.raw_item)
            add_edge(
                event_node,
                raw_node,
                "event_has_raw_item",
                "based on raw item",
                "The raw source record is attached to this event.",
                strength=0.6,
            )
            _add_raw_item_neighbors(add_node, add_edge, event_item.raw_item)


def _add_claim_neighbors(add_node, add_edge, claim: Claim) -> None:
    claim_node = _add_claim(add_node, claim)
    if claim.event and event_lineage_allowed(claim.event):
        event_node = _add_event(add_node, claim.event)
        add_edge(event_node, claim_node, "event_has_claim", "has claim", "This claim is stored under the event.", strength=0.82)
    for link in claim.claim_entities:
        entity_node = _add_entity(add_node, link.entity)
        add_edge(
            claim_node,
            entity_node,
            "claim_mentions_entity",
            "mentions",
            f"Claim references entity as {link.role or 'related entity'}.",
            strength=0.54,
        )
    for evidence in claim.evidence_items:
        if not evidence_lineage_allowed(evidence):
            continue
        evidence_node = _add_evidence(add_node, evidence)
        label = _support_label(evidence.support_type)
        add_edge(
            claim_node,
            evidence_node,
            "claim_evidence",
            label,
            f"Evidence relation is {evidence.support_type.value}.",
            strength=0.9 if evidence.support_type in {SupportType.supports, SupportType.primary_evidence} else 0.72,
        )
        if evidence.source:
            source_node = _add_source(add_node, evidence.source)
            add_edge(
                evidence_node, source_node, "evidence_from_source", "from source", "Evidence is attributed to this source.", strength=0.78
            )
        if evidence.raw_item:
            raw_node = _add_raw_item(add_node, evidence.raw_item)
            add_edge(
                evidence_node,
                raw_node,
                "evidence_from_raw_item",
                "from raw item",
                "Evidence was extracted from this raw source record.",
                strength=0.72,
            )
            _add_raw_item_neighbors(add_node, add_edge, evidence.raw_item)
    for gap in claim.evidence_gaps:
        gap_node = _add_gap(add_node, gap)
        add_edge(
            claim_node, gap_node, "claim_has_evidence_gap", "evidence gap", "The claim still has an explicit evidence gap.", strength=0.7
        )


def _add_raw_item_neighbors(add_node, add_edge, raw_item: RawItem) -> None:
    raw_node = _add_raw_item(add_node, raw_item)
    if raw_item.source:
        source_node = _add_source(add_node, raw_item.source)
        add_edge(raw_node, source_node, "raw_item_from_source", "from source", "The raw item was fetched from this source.", strength=0.68)


def _add_source_neighbors(add_node, add_edge, source: Source) -> None:
    source_node = _add_source(add_node, source)
    for raw_item in sorted(source.raw_items, key=lambda item: item.fetched_at, reverse=True)[:8]:
        if raw_item.data_origin in {DataOrigin.seed, DataOrigin.fixture}:
            continue
        raw_node = _add_raw_item(add_node, raw_item)
        add_edge(raw_node, source_node, "raw_item_from_source", "from source", "The raw item was fetched from this source.", strength=0.68)
    for evidence in sorted(source.evidence_items, key=lambda item: item.extracted_at, reverse=True)[:8]:
        if not evidence_lineage_allowed(evidence):
            continue
        evidence_node = _add_evidence(add_node, evidence)
        add_edge(evidence_node, source_node, "evidence_from_source", "from source", "Evidence is attributed to this source.", strength=0.78)
        if evidence.claim and claim_lineage_allowed(evidence.claim):
            claim_node = _add_claim(add_node, evidence.claim)
            add_edge(
                claim_node,
                evidence_node,
                "claim_evidence",
                _support_label(evidence.support_type),
                f"Evidence relation is {evidence.support_type.value}.",
                strength=0.82,
            )


def _support_label(support_type: SupportType) -> str:
    labels = {
        SupportType.supports: "supports",
        SupportType.primary_evidence: "primary evidence",
        SupportType.contradicts: "contradicts",
        SupportType.mentions: "mentions",
        SupportType.context: "context",
        SupportType.secondary_report: "secondary report",
    }
    return labels.get(support_type, support_type.value)


def _suggested_questions(nodes: dict[str, dict]) -> list[str]:
    claim = next((node for node in nodes.values() if node["nodeType"] == "claim"), None)
    event = next((node for node in nodes.values() if node["nodeType"] == "event"), None)
    source = next((node for node in nodes.values() if node["nodeType"] == "source"), None)
    questions = []
    if claim:
        questions.append(f"What evidence supports or limits this claim: {claim['label']}")
    if event:
        questions.append(f"What changed most recently in this event: {event['label']}")
    if source:
        questions.append(f"Can this source confirm facts or only generate signals: {source['label']}")
    return questions[:3]
