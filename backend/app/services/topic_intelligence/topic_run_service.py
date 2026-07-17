from datetime import datetime
from uuid import UUID

from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.api.errors import api_error
from app.api.serializers import claim_item, entity_ref, evidence_gap_item, evidence_item, event_list_item, number, raw_item_item
from app.core.config import get_settings
from app.models import (
    Claim,
    ClaimEntity,
    DataOrigin,
    Entity,
    Event,
    EventEntity,
    EventItem,
    Evidence,
    EvidenceGap,
    GraphBuildRun,
    RawItem,
    TopicRun,
    TopicRunClaim,
    TopicRunEvent,
    TopicRunRawItem,
    TopicRunStatus,
)
from app.models.enums import SourceType
from app.services import events_service
from app.services.clustering.event_candidate_generator import run_clustering
from app.services.data_origin_guard import RealIngestionDisabledError, claim_lineage_allowed, event_lineage_allowed, evidence_lineage_allowed, raw_item_lineage_allowed
from app.services.extraction.extraction_runner import run_extraction_for_raw_item
from app.services.graph.graph_builder import build_graph
from app.services.ingestion.ingestion_runner import run_fetch_sources
from app.services.scoring.scoring_runner import recompute_event
from app.services.topic_intelligence import query_planner
from app.services.topic_intelligence.auto_review_policy import auto_review_topic_raw_items
from app.services.topic_intelligence.intelligence_report_builder import build_report
from app.services.topic_intelligence.query_planner import normalize_topic
from app.services.topic_intelligence.source_planner import build_source_plan
from app.services.topic_intelligence.topic_evaluation_runner import evaluate_topic_run
from app.services.topic_intelligence.topic_graph_view_builder import build_graph_view
from app.services.topic_intelligence.topic_run_audit_logger import append_audit
from app.services.topic_intelligence.topic_schemas import TopicRunCreateRequest


def create_topic_run(db: Session, payload: TopicRunCreateRequest) -> dict:
    normalized = normalize_topic(payload.topic)
    run = TopicRun(
        user_id=payload.userId,
        topic=payload.topic,
        normalized_topic=normalized,
        language=query_planner.detect_language(normalized),
        status=TopicRunStatus.pending,
        topic_metadata={
            "filters": {
                "dateFrom": payload.dateFrom.isoformat() if payload.dateFrom else None,
                "dateTo": payload.dateTo.isoformat() if payload.dateTo else None,
                "sourceTypes": [item.value for item in payload.sourceTypes],
                "sourceCategories": list(payload.sourceCategories),
                "includeCommunitySignals": payload.includeCommunitySignals,
                "requirePrimaryEvidence": payload.requirePrimaryEvidence,
                "minConfidence": payload.minConfidence,
                "minSignal": payload.minSignal,
            },
            "ephemeral": True,
            "warnings": [],
            "evaluation": None,
        },
    )
    db.add(run)
    db.commit()
    db.refresh(run)
    return {"topicRun": topic_run_payload(run)}


def list_topic_runs(db: Session, *, limit: int, offset: int) -> dict:
    query = db.query(TopicRun)
    total = query.count()
    runs = query.order_by(TopicRun.created_at.desc()).offset(offset).limit(limit).all()
    return {"items": [topic_run_payload(run) for run in runs], "limit": limit, "offset": offset, "total": total}


def topic_run_or_404(db: Session, topic_run_id: UUID) -> TopicRun:
    run = db.get(TopicRun, topic_run_id)
    if run is None:
        raise api_error(404, "TOPIC_RUN_NOT_FOUND", "TopicRun was not found.", {"topicRunId": str(topic_run_id)})
    return run


def crawl_topic_run(db: Session, topic_run_id: UUID) -> dict:
    """Phase 1: ingest real source data for this TopicRun.

    Runs planning + source planning + ingestion + binding only. Stops before
    extraction so the user can review what was crawled and decide whether to
    spend an LLM call on analysis.

    Terminal state for crawl-only is ``discovering_sources``-equivalent;
    callers can then trigger ``analyze_topic_run`` to continue.
    """
    run = topic_run_or_404(db, topic_run_id)
    if run.status not in {TopicRunStatus.pending, TopicRunStatus.needs_review, TopicRunStatus.partial_success, TopicRunStatus.failed}:
        raise api_error(409, "TOPIC_RUN_ALREADY_STARTED", "TopicRun is already active or complete.", {"status": run.status.value})
    run.started_at = datetime.utcnow()
    run.finished_at = None
    run.error_message = None
    _set_status(run, TopicRunStatus.planning, "planning", "started")
    plan = query_planner.build_query_plan(run)
    db.add(plan)
    db.flush()
    run.query_plan_id = plan.id

    source_types = _requested_source_types(run)
    _set_status(run, TopicRunStatus.discovering_sources, "source_planning", "started")
    source_plan = build_source_plan(run, requested_source_types=source_types)
    db.add(source_plan)
    db.flush()
    run.source_plan_id = source_plan.id

    _set_status(run, TopicRunStatus.ingesting, "ingestion", "started")
    _run_ingestion(db, run, source_plan.allowed_source_ids)
    _bind_topic_records(db, run)
    db.flush()

    # Query-driven discovery — runs the user's selected categories with the
    # topic's expanded queries through universal connectors (Google News,
    # Wikipedia, Reddit search, arXiv, HN, GitHub). This is what lets the user
    # search arbitrary topics like "加拿大移民政策" or "NVIDIA" without
    # pre-registering a relevant source.
    from app.services.ingestion.discovery_dispatcher import discover_for_topic_run
    filters = (run.topic_metadata or {}).get("filters", {})
    selected_categories = filters.get("sourceCategories") or []
    if selected_categories:
        append_audit(run, "discovery", "started", details={"categories": selected_categories})
        queries: list[str] = [run.normalized_topic]
        if run.query_plan and run.query_plan.expanded_queries:
            queries.extend(run.query_plan.expanded_queries)
        summary = discover_for_topic_run(
            db,
            topic_run=run,
            categories=selected_categories,
            queries=queries,
            per_query_limit=6,
        )
        append_audit(run, "discovery", "succeeded", details=summary)
        db.flush()

    # Expire so _refresh_counts reads the freshly inserted bindings.
    db.expire(run, ["raw_items", "events", "claims"])
    _refresh_counts(run)
    db.flush()

    # The audit log is the source of truth for crawl-phase completion;
    # status remains at ``ingesting`` until ``analyze_topic_run`` runs.
    append_audit(run, "crawl", "succeeded", details={"rawItems": run.raw_items_count})
    db.commit()
    db.refresh(run)
    return {"topicRun": topic_run_payload(run)}


def analyze_topic_run(db: Session, topic_run_id: UUID) -> dict:
    """Phase 2: extract claims, score, cluster, build graph, generate report.

    Must be called after ``crawl_topic_run`` (or the legacy ``start_topic_run``).
    This is the LLM-heavy phase; the active provider is whatever was set via
    ``POST /api/settings/llm-provider``.
    """
    run = topic_run_or_404(db, topic_run_id)
    if run.raw_items_count == 0:
        raise api_error(409, "ANALYZE_REQUIRES_CRAWL", "No RawItems bound to this TopicRun. Run crawl first.", {"status": run.status.value})
    run.error_message = None

    _set_status(run, TopicRunStatus.extracting, "extraction", "started")
    _run_extraction(db, run)
    _bind_topic_records(db, run)

    _set_status(run, TopicRunStatus.scoring, "scoring", "started")
    _run_scoring(db, run)

    _set_status(run, TopicRunStatus.clustering, "clustering", "started")
    _run_clustering(db, run)
    _bind_topic_records(db, run)

    _set_status(run, TopicRunStatus.building_graph, "graph", "started")
    graph_run = _run_graph(db, run)

    _set_status(run, TopicRunStatus.generating_report, "report", "started")
    report = build_report(run)
    db.add(report)
    db.flush()
    run.final_report_id = report.id

    _set_status(run, TopicRunStatus.evaluating, "evaluation", "started")
    evaluation = evaluate_topic_run(run)
    metadata = dict(run.topic_metadata or {})
    metadata["evaluation"] = evaluation
    run.topic_metadata = metadata

    _refresh_counts(run)
    has_critical = any(item["severity"] == "critical" for item in evaluation["findings"])
    if has_critical:
        run.status = TopicRunStatus.needs_review
    elif run.evidence_count == 0:
        run.status = TopicRunStatus.needs_review
    elif run.raw_items_count == 0 or run.claims_count == 0:
        run.status = TopicRunStatus.partial_success
    else:
        run.status = TopicRunStatus.completed
    run.finished_at = datetime.utcnow()
    append_audit(run, "completed", run.status.value, details={"graphBuildRunId": str(graph_run.id) if graph_run else None})
    db.commit()
    db.refresh(run)
    return {"topicRun": topic_run_payload(run)}


def start_topic_run(db: Session, topic_run_id: UUID) -> dict:
    """Backwards-compatible end-to-end run: crawl + analyze in one call."""
    crawl_topic_run(db, topic_run_id)
    return analyze_topic_run(db, topic_run_id)


def cancel_topic_run(db: Session, topic_run_id: UUID) -> dict:
    run = topic_run_or_404(db, topic_run_id)
    run.status = TopicRunStatus.failed
    run.finished_at = datetime.utcnow()
    run.error_message = "TopicRun was cancelled."
    append_audit(run, "cancel", "failed", run.error_message)
    db.commit()
    db.refresh(run)
    return {"topicRun": topic_run_payload(run)}


def topic_run_status(db: Session, topic_run_id: UUID) -> dict:
    run = topic_run_or_404(db, topic_run_id)
    metadata = run.topic_metadata or {}
    return {
        "topicRunId": run.id,
        "status": run.status,
        "stages": metadata.get("stages") or [],
        "counts": _counts(run),
        "errors": [run.error_message] if run.error_message else [],
        "warnings": metadata.get("warnings") or [],
    }


def list_raw_items(db: Session, topic_run_id: UUID) -> dict:
    run = topic_run_or_404(db, topic_run_id)
    return {"topicRunId": run.id, "items": [raw_item_item(link.raw_item) for link in run.raw_items if raw_item_lineage_allowed(link.raw_item)]}


def list_events(db: Session, topic_run_id: UUID) -> dict:
    run = topic_run_or_404(db, topic_run_id)
    return {"topicRunId": run.id, "items": [event_list_item(link.event, *events_service._event_counts(link.event)) for link in run.events if event_lineage_allowed(link.event)]}


def list_claims(db: Session, topic_run_id: UUID) -> dict:
    run = topic_run_or_404(db, topic_run_id)
    return {"topicRunId": run.id, "items": [claim_item(link.claim) for link in run.claims if claim_lineage_allowed(link.claim)]}


def list_evidence(db: Session, topic_run_id: UUID) -> dict:
    run = topic_run_or_404(db, topic_run_id)
    claim_ids = [link.claim_id for link in run.claims]
    items = [item for item in db.query(Evidence).filter(Evidence.claim_id.in_(claim_ids)).all() if evidence_lineage_allowed(item)] if claim_ids else []
    return {"topicRunId": run.id, "items": [evidence_item(item) for item in items]}


def list_entities(db: Session, topic_run_id: UUID) -> dict:
    run = topic_run_or_404(db, topic_run_id)
    entities: dict[UUID, dict] = {}
    for link in run.events:
        for entity_link in link.event.event_entities:
            entities[entity_link.entity_id] = entity_ref(entity_link.entity, entity_link.role)
    for link in run.claims:
        for entity_link in link.claim.claim_entities:
            entities[entity_link.entity_id] = entity_ref(entity_link.entity, entity_link.role)
    return {"topicRunId": run.id, "items": list(entities.values())}


def list_evidence_gaps(db: Session, topic_run_id: UUID) -> dict:
    run = topic_run_or_404(db, topic_run_id)
    claim_ids = [link.claim_id for link in run.claims]
    gaps = db.query(EvidenceGap).filter(EvidenceGap.claim_id.in_(claim_ids)).all() if claim_ids else []
    return {"topicRunId": run.id, "items": [evidence_gap_item(gap) for gap in gaps if gap.claim and claim_lineage_allowed(gap.claim)]}


def get_report(db: Session, topic_run_id: UUID) -> dict:
    run = topic_run_or_404(db, topic_run_id)
    if run.report is None:
        raise api_error(404, "TOPIC_REPORT_NOT_FOUND", "TopicRun report was not found.", {"topicRunId": str(topic_run_id)})
    return {"topicRunId": run.id, "report": report_payload(run.report)}


def regenerate_report(db: Session, topic_run_id: UUID) -> dict:
    run = topic_run_or_404(db, topic_run_id)
    if run.report is not None:
        db.delete(run.report)
        db.flush()
    report = build_report(run)
    db.add(report)
    db.flush()
    run.final_report_id = report.id
    db.commit()
    db.refresh(report)
    return {"topicRunId": run.id, "report": report_payload(report)}


def get_graph(db: Session, topic_run_id: UUID) -> dict:
    run = topic_run_or_404(db, topic_run_id)
    if run.graph_view is None:
        graph_view = build_graph_view(run)
        db.add(graph_view)
        db.commit()
        db.refresh(run)
    return {"topicRunId": run.id, "graph": graph_payload(run.graph_view)}


def get_graph_paths(db: Session, topic_run_id: UUID) -> dict:
    graph = get_graph(db, topic_run_id)["graph"]
    evidence_edges = [edge for edge in graph["edges"] if edge["type"].startswith("claim_")]
    return {"topicRunId": topic_run_id, "paths": [{"edges": evidence_edges, "nodes": graph["nodes"], "label": "topic_graph_paths"}] if evidence_edges else []}


def get_evaluation(db: Session, topic_run_id: UUID) -> dict:
    run = topic_run_or_404(db, topic_run_id)
    return {"topicRunId": run.id, "evaluation": (run.topic_metadata or {}).get("evaluation") or evaluate_topic_run(run)}


def run_evaluation(db: Session, topic_run_id: UUID) -> dict:
    run = topic_run_or_404(db, topic_run_id)
    evaluation = evaluate_topic_run(run)
    metadata = dict(run.topic_metadata or {})
    metadata["evaluation"] = evaluation
    run.topic_metadata = metadata
    db.commit()
    return {"topicRunId": run.id, "evaluation": evaluation}


def topic_run_payload(run: TopicRun) -> dict:
    return {
        "id": run.id,
        "userId": run.user_id,
        "topic": run.topic,
        "normalizedTopic": run.normalized_topic,
        "language": run.language,
        "status": run.status,
        "createdAt": run.created_at,
        "startedAt": run.started_at,
        "finishedAt": run.finished_at,
        "queryPlanId": run.query_plan_id,
        "sourcePlanId": run.source_plan_id,
        "rawItemsCount": run.raw_items_count,
        "claimsCount": run.claims_count,
        "evidenceCount": run.evidence_count,
        "eventsCount": run.events_count,
        "graphNodesCount": run.graph_nodes_count,
        "graphEdgesCount": run.graph_edges_count,
        "finalReportId": run.final_report_id,
        "errorMessage": run.error_message,
        "metadata": run.topic_metadata,
        "queryPlan": query_plan_payload(run.query_plan) if run.query_plan else None,
        "sourcePlan": source_plan_payload(run.source_plan) if run.source_plan else None,
    }


def query_plan_payload(plan) -> dict:
    return {
        "id": plan.id,
        "topicRunId": plan.topic_run_id,
        "originalQuery": plan.original_query,
        "normalizedQuery": plan.normalized_query,
        "expandedQueries": plan.expanded_queries,
        "languageVariants": plan.language_variants,
        "entityHints": plan.entity_hints,
        "topicCategory": plan.topic_category,
        "createdAt": plan.created_at,
        "metadata": plan.plan_metadata,
    }


def source_plan_payload(plan) -> dict:
    return {
        "id": plan.id,
        "topicRunId": plan.topic_run_id,
        "allowedSourceIds": plan.allowed_source_ids,
        "blockedSourceIds": plan.blocked_source_ids,
        "sourceTypes": plan.source_types,
        "policyReasons": plan.policy_reasons,
        "createdAt": plan.created_at,
        "metadata": plan.plan_metadata,
    }


def report_payload(report) -> dict:
    return {
        "id": report.id,
        "topicRunId": report.topic_run_id,
        "title": report.title,
        "executiveSummary": report.executive_summary,
        "confirmedFindings": report.confirmed_findings,
        "reportedClaims": report.reported_claims,
        "communitySignals": report.community_signals,
        "disputedPoints": report.disputed_points,
        "evidenceGaps": report.evidence_gaps,
        "keyEntities": report.key_entities,
        "timelineSummary": report.timeline_summary,
        "graphSummary": report.graph_summary,
        "sourceSummary": report.source_summary,
        "confidenceSummary": report.confidence_summary,
        "signalSummary": report.signal_summary,
        "limitations": report.limitations,
        "citations": report.citations,
        "createdAt": report.created_at,
        "metadata": report.report_metadata,
    }


def graph_payload(graph_view) -> dict:
    return {
        "id": graph_view.id,
        "topicRunId": graph_view.topic_run_id,
        "graphBuildRunId": graph_view.graph_build_run_id,
        "nodes": graph_view.nodes_json,
        "edges": graph_view.edges_json,
        "layout": graph_view.layout_json,
        "createdAt": graph_view.created_at,
    }


def _requested_source_types(run: TopicRun):
    values = (run.topic_metadata or {}).get("filters", {}).get("sourceTypes") or []
    return [SourceType(value) for value in values]


def _set_status(run: TopicRun, status: TopicRunStatus, stage: str, message: str) -> None:
    run.status = status
    append_audit(run, stage, status.value, message)


def _run_ingestion(db: Session, run: TopicRun, source_ids: list[str]) -> None:
    if not source_ids:
        _warn(run, "No policy-allowed sources are available for this topic.")
        return
    source_uuids = [UUID(value) for value in source_ids]
    try:
        result = run_fetch_sources(db, source_ids=source_uuids, limit_per_source=5, dry_run=not get_settings().real_ingestion_enabled)
        append_audit(run, "ingestion", "succeeded", details={"pipelineRunId": str(result["pipelineRun"].id), "dryRun": not get_settings().real_ingestion_enabled})
        if not get_settings().real_ingestion_enabled:
            _warn(run, "REAL_INGESTION_ENABLED is false; ingestion ran as dry-run and did not write RawItems.")
    except RealIngestionDisabledError as exc:
        _warn(run, "REAL_INGESTION_ENABLED is false; write ingestion was blocked.")
        append_audit(run, "ingestion", "blocked", details={"pipelineRunId": str(exc.pipeline_run_id)})


def _run_extraction(db: Session, run: TopicRun) -> None:
    auto_review_summary = auto_review_topic_raw_items(db, run)
    append_audit(run, "auto_review", "succeeded", details=auto_review_summary)
    # Query bindings directly — `run.raw_items` may be stale because
    # _bind_raw_item adds TopicRunRawItem via db.add() not via the relationship.
    from app.models import ExtractionReviewItem, ExtractionReviewStatus, ExtractionReviewType, EventItem, TopicRunRawItem  # local import to avoid cycle
    from app.models.enums import EventStatus
    from app.services.extraction import admin_extraction_service

    raw_items = (
        db.query(RawItem)
        .join(TopicRunRawItem, TopicRunRawItem.raw_item_id == RawItem.id)
        .filter(TopicRunRawItem.topic_run_id == run.id)
        .all()
    )

    # Ensure every approved RawItem has a candidate Event before extraction —
    # claim approval rejects review items without an associated event. We
    # create one minimal candidate Event per RawItem that lacks one, modeling
    # the simplest single-source cluster. Real clustering (Step 8A) runs
    # afterwards and can merge these.
    events_created = 0
    for raw in raw_items:
        if raw.review_status.value not in {"reviewed", "event_candidate_created", "attached_to_event"}:
            continue
        if raw.event_items:
            continue
        event = Event(
            title=(raw.title or "Untitled source")[:240],
            summary=(raw.snippet or raw.title or "")[:480],
            category=(run.query_plan.topic_category if run.query_plan else None),
            status=EventStatus.weak_signal,
            data_origin=raw.data_origin,
        )
        db.add(event)
        db.flush()
        db.add(EventItem(event_id=event.id, raw_item_id=raw.id, relevance_score=80))
        events_created += 1
    if events_created:
        db.flush()
        # Refresh raw_items so `raw.event_items` reflects the new EventItem rows.
        for raw in raw_items:
            db.refresh(raw)
    append_audit(run, "candidate_event_seed", "succeeded", details={"events_created": events_created})
    extraction_run_ids: list[str] = []
    for raw in raw_items:
        if raw.review_status.value not in {"reviewed", "event_candidate_created", "attached_to_event"}:
            continue
        try:
            extraction_run = run_extraction_for_raw_item(db, raw.id)
            extraction_run_ids.append(str(extraction_run.id))
            append_audit(run, "extraction", "succeeded", details={"rawItemId": str(raw.id), "extractionRunId": str(extraction_run.id)})
        except Exception as exc:  # noqa: BLE001
            append_audit(run, "extraction", "skipped", str(exc), {"rawItemId": str(raw.id)})

    # Auto-approve extraction review items from any RawItem bound to this
    # TopicRun that was either freshly auto-reviewed this run OR was already
    # marked reviewed/event_candidate_created/attached_to_event upstream.
    # Order matters: entities first (claims may reference them), then claims,
    # then evidence_link/evidence_gap which depend on the resulting Claim rows.
    eligible_raw_ids = [
        raw.id for raw in raw_items
        if raw.review_status.value in {"reviewed", "event_candidate_created", "attached_to_event"}
    ]
    review_items = (
        db.query(ExtractionReviewItem)
        .filter(
            ExtractionReviewItem.raw_item_id.in_(eligible_raw_ids),
            ExtractionReviewItem.status == ExtractionReviewStatus.pending,
        )
        .all()
        if eligible_raw_ids
        else []
    )
    ordered = sorted(
        review_items,
        key=lambda i: {
            ExtractionReviewType.entity: 0,
            ExtractionReviewType.claim: 1,
            ExtractionReviewType.evidence_link: 2,
            ExtractionReviewType.evidence_gap: 3,
            ExtractionReviewType.contradiction: 4,
        }.get(i.review_type, 9),
    )

    # Build a fallback eventId map for each eligible RawItem from its current
    # EventItem rows — so we can patch review items whose payload predates the
    # candidate-event seed step.
    from app.models import EventItem as _EventItem
    raw_to_event = {}
    if eligible_raw_ids:
        ev_links = db.query(_EventItem).filter(_EventItem.raw_item_id.in_(eligible_raw_ids)).all()
        for link in ev_links:
            raw_to_event.setdefault(link.raw_item_id, str(link.event_id))

    approved = 0
    failed = 0
    for item in ordered:
        # Patch missing eventId in payload from current EventItem links.
        if item.review_type in (ExtractionReviewType.claim, ExtractionReviewType.evidence_link):
            payload = dict(item.payload or {})
            if not payload.get("eventId") and item.raw_item_id in raw_to_event:
                payload["eventId"] = raw_to_event[item.raw_item_id]
                item.payload = payload
                db.flush()
        try:
            admin_extraction_service.approve_review_item(
                db, item.id, reviewer_notes="auto_approved by topic pipeline (trusted source)"
            )
            approved += 1
        except Exception as exc:  # noqa: BLE001
            failed += 1
            append_audit(
                run,
                "auto_approve_review",
                "skipped",
                str(exc)[:200],
                {"reviewItemId": str(item.id), "reviewType": item.review_type.value},
            )

    append_audit(
        run,
        "auto_approve_review",
        "succeeded",
        details={"approved": approved, "failed": failed, "total": len(ordered)},
    )


def _run_scoring(db: Session, run: TopicRun) -> None:
    for link in list(run.events):
        try:
            recompute_event(db, link.event_id)
        except Exception as exc:  # noqa: BLE001
            append_audit(run, "scoring", "skipped", str(exc), {"eventId": str(link.event_id)})


def _run_clustering(db: Session, run: TopicRun) -> None:
    try:
        clustering_run = run_clustering(db, limit=200)
        append_audit(run, "clustering", "succeeded", details={"clusteringRunId": str(clustering_run.id)})
    except Exception as exc:  # noqa: BLE001
        append_audit(run, "clustering", "skipped", str(exc))


def _run_graph(db: Session, run: TopicRun) -> GraphBuildRun | None:
    graph_run = None
    try:
        graph_run = build_graph(db)
    except Exception as exc:  # noqa: BLE001
        append_audit(run, "graph_build", "skipped", str(exc))
    graph_view = build_graph_view(run, graph_build_run_id=graph_run.id if graph_run else None)
    db.add(graph_view)
    db.flush()
    return graph_run


def _bind_topic_records(db: Session, run: TopicRun) -> None:
    # The bindings collections (run.raw_items, run.events, run.claims) may be
    # stale because earlier pipeline stages add TopicRunRawItem/Event/Claim via
    # db.add() rather than via the relationship API. Expire them so the queries
    # below see the latest state.
    db.expire(run, ["raw_items", "events", "claims"])
    queries = run.query_plan.expanded_queries if run.query_plan else [run.normalized_topic]
    allowed_source_ids = {UUID(value) for value in (run.source_plan.allowed_source_ids if run.source_plan else [])}
    raw_query = db.query(RawItem).filter(RawItem.data_origin == DataOrigin.real_ingestion)
    if allowed_source_ids:
        raw_query = raw_query.filter(RawItem.source_id.in_(allowed_source_ids))
    for raw in raw_query.all():
        score, matched = _text_match_score([raw.title, raw.snippet, raw.raw_text, raw.url], queries)
        if score:
            _bind_raw_item(db, run, raw, score, matched)
    for claim in db.query(Claim).all():
        if not claim_lineage_allowed(claim):
            continue
        score, matched = _text_match_score([claim.text, claim.event.title, claim.event.summary], queries)
        if score or any(evidence.raw_item_id in [link.raw_item_id for link in run.raw_items] for evidence in claim.evidence_items):
            _bind_claim(db, run, claim, max(score, 70), matched or run.normalized_topic)
            _bind_event(db, run, claim.event, max(score, 65), "topic claim matched")
    for event in db.query(Event).all():
        if not event_lineage_allowed(event):
            continue
        score, matched = _text_match_score([event.title, event.summary, event.category], queries)
        if score:
            _bind_event(db, run, event, score, f"matched query {matched}")
    _refresh_counts(run)


def _bind_raw_item(db: Session, run: TopicRun, raw: RawItem, score: float, query: str) -> None:
    if not raw_item_lineage_allowed(raw):
        return
    if any(link.raw_item_id == raw.id for link in run.raw_items):
        return
    existing = db.query(TopicRunRawItem).filter(TopicRunRawItem.topic_run_id == run.id, TopicRunRawItem.raw_item_id == raw.id).first()
    if existing is None:
        db.add(TopicRunRawItem(topic_run_id=run.id, raw_item_id=raw.id, source_id=raw.source_id, relevance_score=score, discovery_query=query))
        db.flush()


def _bind_claim(db: Session, run: TopicRun, claim: Claim, score: float, reason: str) -> None:
    if not claim_lineage_allowed(claim):
        return
    if any(link.claim_id == claim.id for link in run.claims):
        return
    existing = db.query(TopicRunClaim).filter(TopicRunClaim.topic_run_id == run.id, TopicRunClaim.claim_id == claim.id).first()
    if existing is None:
        db.add(TopicRunClaim(topic_run_id=run.id, claim_id=claim.id, relevance_score=score, reason=reason))
        db.flush()


def _bind_event(db: Session, run: TopicRun, event: Event, score: float, reason: str) -> None:
    if not event_lineage_allowed(event):
        return
    if any(link.event_id == event.id for link in run.events):
        return
    existing = db.query(TopicRunEvent).filter(TopicRunEvent.topic_run_id == run.id, TopicRunEvent.event_id == event.id).first()
    if existing is None:
        db.add(TopicRunEvent(topic_run_id=run.id, event_id=event.id, relevance_score=score, reason=reason))
        db.flush()


def _text_match_score(values: list[str | None], queries: list[str]) -> tuple[float, str | None]:
    haystack = " ".join(value or "" for value in values).lower()
    for query in queries:
        needle = query.lower()
        if needle and needle in haystack:
            return 95 if len(needle) > 4 else 70, query
    terms = {term.lower() for query in queries for term in query.split() if len(term) > 3}
    matched = [term for term in terms if term in haystack]
    if matched:
        return min(85, 45 + len(matched) * 10), matched[0]
    return 0, None


def _refresh_counts(run: TopicRun) -> None:
    run.raw_items_count = len([link for link in run.raw_items if raw_item_lineage_allowed(link.raw_item)])
    run.claims_count = len([link for link in run.claims if claim_lineage_allowed(link.claim)])
    run.events_count = len([link for link in run.events if event_lineage_allowed(link.event)])
    run.evidence_count = sum(1 for link in run.claims for evidence in link.claim.evidence_items if evidence_lineage_allowed(evidence))
    if run.graph_view:
        run.graph_nodes_count = len(run.graph_view.nodes_json or [])
        run.graph_edges_count = len(run.graph_view.edges_json or [])


def _counts(run: TopicRun) -> dict:
    _refresh_counts(run)
    return {
        "rawItems": run.raw_items_count,
        "claims": run.claims_count,
        "evidence": run.evidence_count,
        "events": run.events_count,
        "graphNodes": run.graph_nodes_count,
        "graphEdges": run.graph_edges_count,
    }


def _warn(run: TopicRun, message: str) -> None:
    metadata = dict(run.topic_metadata or {})
    warnings = list(metadata.get("warnings") or [])
    warnings.append(message)
    metadata["warnings"] = warnings
    run.topic_metadata = metadata
