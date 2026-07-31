import re
from uuid import UUID

from sqlalchemy.orm import Session

from app.models import (
    Claim,
    Event,
    Evidence,
    EvidenceGap,
    GraphEdge,
    GraphEdgeType,
    GraphNode,
    GraphNodeType,
    GraphRetrievalQueryType,
    ScoreExplanation,
    TimelineItem,
)
from app.services.ask.ask_schemas import AskQueryType
from app.services.ask.metadata_filter_builder import RetrievalFilters, claim_ids_for_filters, evidence_passes_filters
from app.services.data_origin_guard import claim_lineage_allowed, event_lineage_allowed, query_without_dev_origins
from app.services.graph.graph_context_builder import build_context as build_graph_context
from app.services.graph.graph_retrieval import retrieve
from app.services.graph.graph_traversal import node_by_ref, path_payload

ASK_TO_GRAPH_QUERY = {
    AskQueryType.claim_support_check: GraphRetrievalQueryType.claim_support_check,
    AskQueryType.contradiction_check: GraphRetrievalQueryType.contradiction_check,
    AskQueryType.source_comparison: GraphRetrievalQueryType.source_comparison,
    AskQueryType.related_event_lookup: GraphRetrievalQueryType.related_event_lookup,
    AskQueryType.entity_event_history: GraphRetrievalQueryType.entity_event_history,
    AskQueryType.evidence_gap_explanation: GraphRetrievalQueryType.evidence_gap_explanation,
    AskQueryType.community_signal_trace: GraphRetrievalQueryType.community_signal_trace,
}

EVIDENCE_EDGE_USAGE = {
    GraphEdgeType.claim_supported_by_evidence: "supporting",
    GraphEdgeType.claim_contradicted_by_evidence: "contradicting",
    GraphEdgeType.claim_mentioned_by_evidence: "mentions_only",
    GraphEdgeType.claim_contextualized_by_evidence: "context",
}

QUESTION_STOP_WORDS = {
    "about",
    "against",
    "and",
    "are",
    "claim",
    "claims",
    "community",
    "confirmed",
    "contradiction",
    "does",
    "event",
    "evidence",
    "explain",
    "for",
    "from",
    "has",
    "have",
    "how",
    "into",
    "is",
    "missing",
    "please",
    "show",
    "signal",
    "source",
    "sources",
    "summarize",
    "summary",
    "support",
    "supported",
    "supports",
    "the",
    "this",
    "what",
    "where",
    "which",
    "why",
    "with",
}


def retrieve_for_ask(db: Session, question: str, query_type: AskQueryType, filters: RetrievalFilters) -> dict:
    scoped_claim_ids = _question_scoped_claim_ids(db, question, filters)
    payload = _payload_for_graph(db, query_type, filters)
    graph_results = _run_graph_queries(
        db,
        query_type,
        payload,
        filters,
        scoped_claim_ids,
    )
    claim_ids = _claim_ids_from_results(db, graph_results, scoped_claim_ids)
    evidence_paths = _claim_evidence_paths(db, claim_ids, filters)
    evidence_by_usage = {"supporting": [], "contradicting": [], "mentions_only": [], "context": []}
    graph_paths = []
    for usage, paths in evidence_paths.items():
        graph_paths.extend(paths)
        for path in paths:
            evidence_id = _first_ref_id(path, GraphNodeType.evidence)
            if evidence_id:
                evidence = db.get(Evidence, evidence_id)
                if evidence and evidence_passes_filters(db, evidence, filters):
                    evidence_by_usage[usage].append({"evidence": evidence, "path": path})

    evidence_gaps = _evidence_gaps(db, claim_ids)
    source_limitations = _source_limitations(db, [item["evidence"] for values in evidence_by_usage.values() for item in values], filters)
    timeline = _timeline(db, filters.event_id, claim_ids)
    score_explanations = _score_explanations(db, filters.event_id, claim_ids)
    trace_id = _last_trace_id(graph_results)
    limitations = []
    for result in graph_results:
        limitations.extend(result.get("limitations", []))
    limitations.extend(source_limitations)
    if filters.require_independent_sources and source_limitations:
        limitations.append("Required independent source threshold was not met.")

    return {
        "queryType": query_type,
        "payload": payload,
        "graphResults": graph_results,
        "graphContexts": [item.get("graphContext") for item in graph_results if item.get("graphContext")],
        "claims": _claims(db, claim_ids),
        "supportingEvidence": evidence_by_usage["supporting"],
        "contradictingEvidence": evidence_by_usage["contradicting"],
        "mentionsOnlyEvidence": evidence_by_usage["mentions_only"],
        "contextEvidence": evidence_by_usage["context"],
        "evidenceGaps": evidence_gaps,
        "sourceLimitations": source_limitations,
        "timeline": timeline,
        "scoreExplanations": score_explanations,
        "graphPaths": graph_paths,
        "limitations": _dedupe(limitations),
        "traceId": trace_id,
    }


def _payload_for_graph(db: Session, query_type: AskQueryType, filters: RetrievalFilters) -> dict:
    if filters.claim_id:
        claim = db.get(Claim, filters.claim_id)
        if claim and claim_lineage_allowed(claim):
            return {"claimId": str(filters.claim_id)}
        return {"blockedNonRealOrigin": True}
    if filters.event_id:
        event = db.get(Event, filters.event_id)
        if event and event_lineage_allowed(event):
            return {"eventId": str(filters.event_id)}
        return {"blockedNonRealOrigin": True}
    if filters.entity:
        entity = (
            db.query(GraphNode).filter(GraphNode.node_type == GraphNodeType.entity, GraphNode.label.ilike(f"%{filters.entity}%")).first()
        )
        if entity:
            return {"entityId": str(entity.ref_id)}
    if filters.source_id:
        return {"sourceIds": [str(filters.source_id)]}
    return {}


def _run_graph_queries(
    db: Session,
    query_type: AskQueryType,
    payload: dict,
    filters: RetrievalFilters,
    scoped_claim_ids: list[UUID],
) -> list[dict]:
    if payload.get("blockedNonRealOrigin"):
        return []
    graph_queries: list[tuple[GraphRetrievalQueryType, dict]] = []
    if query_type in ASK_TO_GRAPH_QUERY:
        if payload:
            graph_queries.append((ASK_TO_GRAPH_QUERY[query_type], payload))
        elif query_type in {
            AskQueryType.claim_support_check,
            AskQueryType.contradiction_check,
            AskQueryType.evidence_gap_explanation,
        }:
            graph_queries.extend((ASK_TO_GRAPH_QUERY[query_type], {"claimId": str(claim_id)}) for claim_id in scoped_claim_ids)
    elif query_type == AskQueryType.event_summary_with_evidence:
        graph_queries.extend(_event_claim_queries(scoped_claim_ids, include_gaps=True))
        if filters.event_id:
            graph_queries.append((GraphRetrievalQueryType.community_signal_trace, {"eventId": str(filters.event_id)}))
    elif query_type == AskQueryType.confidence_explanation:
        graph_queries.extend(_event_claim_queries(scoped_claim_ids, include_gaps=True))
    elif query_type == AskQueryType.signal_explanation and filters.event_id:
        graph_queries.append((GraphRetrievalQueryType.community_signal_trace, {"eventId": str(filters.event_id)}))
    if not graph_queries and filters.claim_id:
        graph_queries.append((GraphRetrievalQueryType.claim_support_check, {"claimId": str(filters.claim_id)}))
    results = []
    for graph_query, graph_payload in graph_queries:
        result = retrieve(db, graph_query, graph_payload)
        result["graphContext"] = build_graph_context(db, graph_query, graph_payload)
        results.append(result)
    return results


def _event_claim_queries(
    claim_ids: list[UUID],
    *,
    include_gaps: bool,
) -> list[tuple[GraphRetrievalQueryType, dict]]:
    queries = []
    for claim_id in claim_ids:
        payload = {"claimId": str(claim_id)}
        queries.append((GraphRetrievalQueryType.claim_support_check, payload))
        queries.append((GraphRetrievalQueryType.contradiction_check, payload))
        if include_gaps:
            queries.append((GraphRetrievalQueryType.evidence_gap_explanation, payload))
    return queries


def _claim_ids_from_results(
    db: Session,
    graph_results: list[dict],
    scoped_claim_ids: list[UUID],
) -> list[UUID]:
    ids = set(scoped_claim_ids)
    for result in graph_results:
        for node in result.get("nodes", []):
            if node["nodeType"] == GraphNodeType.claim:
                claim = db.get(Claim, node["refId"])
                if claim and claim_lineage_allowed(claim):
                    ids.add(node["refId"])
    return list(ids)


def _question_scoped_claim_ids(
    db: Session,
    question: str,
    filters: RetrievalFilters,
) -> list[UUID]:
    """Apply deterministic lexical retrieval when no object scope is supplied.

    An unscoped question must never silently expand to every claim in the
    database. Explicit IDs/watchlists/entities remain the strongest scope;
    otherwise claims are ranked by overlap with the user's actual question.
    """
    candidate_ids = claim_ids_for_filters(db, filters)
    if not candidate_ids:
        return []
    if any(
        (
            filters.claim_id,
            filters.event_id,
            filters.entity,
            filters.source_id,
            filters.watchlist_id,
            filters.watchlist_claim_ids,
            filters.watchlist_event_ids,
        )
    ):
        return candidate_ids[:24]

    terms = {
        token for token in re.findall(r"[^\W_]+", question.lower(), flags=re.UNICODE) if len(token) > 1 and token not in QUESTION_STOP_WORDS
    }
    if not terms:
        return []

    claims = db.query(Claim).join(Event, Event.id == Claim.event_id).filter(Claim.id.in_(candidate_ids)).all()
    ranked: list[tuple[int, float, UUID]] = []
    for claim in claims:
        haystack = " ".join(
            filter(
                None,
                [
                    claim.text,
                    claim.event.title if claim.event else None,
                    claim.event.summary if claim.event else None,
                    claim.event.category if claim.event else None,
                ],
            )
        ).lower()
        matched = sum(1 for term in terms if term in haystack)
        if matched:
            ranked.append((matched, float(claim.confidence_score or 0), claim.id))

    ranked.sort(key=lambda item: (item[0], item[1]), reverse=True)
    return [claim_id for _, _, claim_id in ranked[:12]]


def _claim_evidence_paths(db: Session, claim_ids: list[UUID], filters: RetrievalFilters) -> dict[str, list[dict]]:
    paths: dict[str, list[dict]] = {"supporting": [], "contradicting": [], "mentions_only": [], "context": []}
    for claim_id in claim_ids:
        claim_node = node_by_ref(db, GraphNodeType.claim, claim_id)
        if claim_node is None:
            continue
        edges = (
            db.query(GraphEdge).filter(GraphEdge.source_node_id == claim_node.id, GraphEdge.edge_type.in_(list(EVIDENCE_EDGE_USAGE))).all()
        )
        for claim_edge in edges:
            evidence_node = claim_edge.target_node
            evidence = db.get(Evidence, evidence_node.ref_id)
            if evidence is None or not evidence_passes_filters(db, evidence, filters):
                continue
            source_edges = (
                db.query(GraphEdge)
                .filter(GraphEdge.source_node_id == evidence_node.id, GraphEdge.edge_type == GraphEdgeType.evidence_from_source)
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
            path_edges = [claim_edge] + source_edges + registry_edges
            path_nodes = [claim_node, evidence_node] + source_nodes + [edge.target_node for edge in registry_edges]
            paths[EVIDENCE_EDGE_USAGE[claim_edge.edge_type]].append(
                path_payload(path_edges, path_nodes, label=f"{EVIDENCE_EDGE_USAGE[claim_edge.edge_type]}_evidence_path")
            )
    return paths


def _first_ref_id(path: dict, node_type: GraphNodeType) -> UUID | None:
    for node in path.get("nodes", []):
        if node["nodeType"] == node_type:
            return node["refId"]
    return None


def _claims(db: Session, claim_ids: list[UUID]) -> list[Claim]:
    if not claim_ids:
        return []
    query = db.query(Claim).join(Event, Event.id == Claim.event_id).filter(Claim.id.in_(claim_ids))
    query = query_without_dev_origins(query, Claim)
    query = query_without_dev_origins(query, Event)
    return query.all()


def _evidence_gaps(db: Session, claim_ids: list[UUID]) -> list[EvidenceGap]:
    if not claim_ids:
        return []
    return db.query(EvidenceGap).filter(EvidenceGap.claim_id.in_(claim_ids)).all()


def _source_limitations(db: Session, evidence_items: list[Evidence], filters: RetrievalFilters) -> list[str]:
    notes = []
    for evidence in evidence_items:
        registry = evidence.source.registry
        if registry is None:
            notes.append(f"Source {evidence.source.name} has no source registry policy.")
        elif not registry.can_confirm_facts:
            notes.append(f"Source {evidence.source.name} cannot confirm facts under source policy.")
        elif registry.requires_corroboration:
            notes.append(f"Source {evidence.source.name} requires corroboration.")
    if filters.require_independent_sources:
        for claim_id in {item.claim_id for item in evidence_items}:
            from app.services.ask.metadata_filter_builder import independent_source_count

            if independent_source_count(db, claim_id) < 2:
                notes.append(f"Claim {claim_id} does not have enough independent sources.")
    return _dedupe(notes)


def _timeline(db: Session, event_id: UUID | None, claim_ids: list[UUID]) -> list[TimelineItem]:
    query = db.query(TimelineItem)
    if event_id:
        query = query.filter(TimelineItem.event_id == event_id)
    elif claim_ids:
        query = query.filter(TimelineItem.claim_id.in_(claim_ids))
    else:
        return []
    query = query_without_dev_origins(query, TimelineItem)
    return query.order_by(TimelineItem.happened_at.asc().nullslast()).limit(20).all()


def _score_explanations(db: Session, event_id: UUID | None, claim_ids: list[UUID]) -> list[ScoreExplanation]:
    explanations = []
    if event_id:
        explanations.extend(
            db.query(ScoreExplanation)
            .filter(ScoreExplanation.target_type == "event", ScoreExplanation.target_id == event_id)
            .order_by(ScoreExplanation.created_at.desc())
            .limit(1)
            .all()
        )
    if claim_ids:
        explanations.extend(
            db.query(ScoreExplanation)
            .filter(ScoreExplanation.target_type == "claim", ScoreExplanation.target_id.in_(claim_ids))
            .order_by(ScoreExplanation.created_at.desc())
            .limit(5)
            .all()
        )
    return explanations


def _last_trace_id(graph_results: list[dict]) -> UUID | None:
    for result in reversed(graph_results):
        if result.get("traceId"):
            return result["traceId"]
    return None


def _dedupe(values: list[str]) -> list[str]:
    return list(dict.fromkeys(value for value in values if value))
