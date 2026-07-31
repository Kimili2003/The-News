import logging
import re
from datetime import timedelta
from typing import Callable
from uuid import UUID

from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.api.errors import api_error
from app.api.serializers import claim_item, entity_ref, event_list_item, evidence_gap_item, evidence_item, raw_item_item
from app.core.config import get_settings
from app.core.time import utc_now
from app.models import (
    Claim,
    DataOrigin,
    Event,
    EventItem,
    Evidence,
    EvidenceGap,
    ExtractionRun,
    GraphBuildRun,
    PipelineRunStatus,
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
from app.services.data_origin_guard import (
    RealIngestionDisabledError,
    claim_lineage_allowed,
    event_lineage_allowed,
    evidence_lineage_allowed,
    raw_item_lineage_allowed,
)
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
from app.services.topic_intelligence.topic_run_audit_logger import append_audit, set_progress
from app.services.topic_intelligence.topic_schemas import TopicRunCreateRequest

MAX_TOPIC_EXTRACTION_ITEMS = 12
logger = logging.getLogger(__name__)
_CANCELLED_MESSAGE = "TopicRun was cancelled."
_CRAWL_ELIGIBLE_STATUSES = {
    TopicRunStatus.pending,
    TopicRunStatus.needs_review,
    TopicRunStatus.partial_success,
    TopicRunStatus.failed,
}
_TERMINAL_STATUSES = {
    TopicRunStatus.needs_review,
    TopicRunStatus.completed,
    TopicRunStatus.failed,
    TopicRunStatus.cancelled,
    TopicRunStatus.partial_success,
}
_ACTIVE_STATUSES = {
    TopicRunStatus.planning,
    TopicRunStatus.discovering_sources,
    TopicRunStatus.ingesting,
    TopicRunStatus.extracting,
    TopicRunStatus.scoring,
    TopicRunStatus.clustering,
    TopicRunStatus.building_graph,
    TopicRunStatus.generating_report,
    TopicRunStatus.evaluating,
}
_INTERRUPTED_MESSAGE = "Pipeline was interrupted by a backend restart. Restart collection to continue."


class TopicRunCancelled(RuntimeError):
    pass


def cleanup_expired_ephemeral_topic_runs(
    db: Session,
    *,
    ttl_hours: int,
    limit: int = 100,
) -> int:
    """Delete expired, unsaved run-scoped artifacts in a bounded batch.

    RawItems, Claims, Evidence, and Events are shared knowledge records and are
    intentionally retained. Cascading the TopicRun removes its query, source
    plan, discovery observations, report, graph view, and run bindings.
    """
    if ttl_hours <= 0 or limit <= 0:
        return 0
    cutoff = utc_now() - timedelta(hours=ttl_hours)
    expired = (
        db.query(TopicRun)
        .filter(
            TopicRun.updated_at < cutoff,
            TopicRun.topic_metadata["ephemeral"].as_boolean().is_(True),
        )
        .order_by(TopicRun.updated_at.asc())
        .limit(limit)
        .all()
    )
    for run in expired:
        db.delete(run)
    if expired:
        db.commit()
    return len(expired)


def recover_interrupted_topic_runs(db: Session) -> int:
    """Fail in-process phases left active by a previous backend process.

    A completed crawl intentionally remains ``ingesting`` while it waits for
    the user to start analysis, so that state is preserved. Other active
    states cannot have a live worker after a single-process backend restart and
    are made explicitly retryable instead of remaining stuck forever.
    """
    candidates = db.query(TopicRun).filter(TopicRun.status.in_(_ACTIVE_STATUSES)).all()
    recovered = 0
    for candidate in candidates:
        if _is_crawl_ready_for_analysis(candidate):
            continue
        previous_status = candidate.status
        claimed = (
            db.query(TopicRun)
            .filter(
                TopicRun.id == candidate.id,
                TopicRun.status == previous_status,
            )
            .update(
                {
                    TopicRun.status: TopicRunStatus.failed,
                    TopicRun.finished_at: utc_now(),
                    TopicRun.error_message: _INTERRUPTED_MESSAGE,
                },
                synchronize_session=False,
            )
        )
        if claimed != 1:
            db.rollback()
            continue
        db.expire(candidate)
        db.refresh(candidate)
        progress = (candidate.topic_metadata or {}).get("progress") or {}
        phase = progress.get("phase") if isinstance(progress, dict) else None
        phase = phase if phase in {"crawl", "analyze"} else "pipeline"
        append_audit(
            candidate,
            "recovery",
            "failed",
            _INTERRUPTED_MESSAGE,
            {"previousStatus": previous_status.value},
        )
        _warn(candidate, _INTERRUPTED_MESSAGE)
        set_progress(
            candidate,
            phase=phase,
            stage="interrupted",
            percent=int(progress.get("percent") or 0) if isinstance(progress, dict) else 0,
            message=_INTERRUPTED_MESSAGE,
            counts=_stored_counts(candidate),
        )
        db.commit()
        recovered += 1
    return recovered


def _is_crawl_ready_for_analysis(run: TopicRun) -> bool:
    if run.status != TopicRunStatus.ingesting or run.raw_items_count <= 0:
        return False
    metadata = run.topic_metadata or {}
    progress = metadata.get("progress")
    progress_complete = (
        isinstance(progress, dict)
        and progress.get("phase") == "crawl"
        and progress.get("stage") == "complete"
        and int(progress.get("percent") or 0) >= 100
    )
    stages = metadata.get("stages")
    crawl_succeeded = isinstance(stages, list) and any(
        isinstance(stage, dict) and stage.get("stage") == "crawl" and stage.get("status") == "succeeded" for stage in stages
    )
    return progress_complete and crawl_succeeded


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


def _claim_phase(
    db: Session,
    topic_run_id: UUID,
    *,
    eligible_statuses: set[TopicRunStatus],
    claimed_status: TopicRunStatus,
    error_code: str,
    error_message: str,
) -> TopicRun:
    """Atomically claim a crawl or analysis phase.

    The HTTP endpoint, SSE starter, and multiple server workers can all race.
    A conditional UPDATE makes the database the source of truth instead of a
    process-local lock. Cancelled runs are deliberately not retryable through
    this implicit path.
    """
    claimed = (
        db.query(TopicRun)
        .filter(
            TopicRun.id == topic_run_id,
            TopicRun.status.in_(eligible_statuses),
            or_(
                TopicRun.error_message.is_(None),
                TopicRun.error_message != _CANCELLED_MESSAGE,
            ),
        )
        .update(
            {
                TopicRun.status: claimed_status,
                TopicRun.error_message: None,
            },
            synchronize_session=False,
        )
    )
    if claimed != 1:
        db.rollback()
        current = topic_run_or_404(db, topic_run_id)
        raise api_error(
            409,
            error_code,
            error_message,
            {"status": current.status.value},
        )
    db.commit()
    return topic_run_or_404(db, topic_run_id)


def crawl_topic_run(db: Session, topic_run_id: UUID) -> dict:
    """Phase 1: ingest real source data for this TopicRun.

    Runs planning + source planning + ingestion + binding only. Stops before
    extraction so the user can review what was crawled and decide whether to
    spend an LLM call on analysis.

    Terminal state for crawl-only is ``discovering_sources``-equivalent;
    callers can then trigger ``analyze_topic_run`` to continue.
    """
    run = _claim_phase(
        db,
        topic_run_id,
        eligible_statuses=_CRAWL_ELIGIBLE_STATUSES,
        claimed_status=TopicRunStatus.planning,
        error_code="TOPIC_RUN_ALREADY_STARTED",
        error_message="TopicRun is already active, complete, or cancelled.",
    )

    try:
        run.started_at = utc_now()
        run.finished_at = None
        run.error_message = None
        metadata = dict(run.topic_metadata or {})
        metadata["cancelRequested"] = False
        run.topic_metadata = metadata

        _set_status(
            run,
            TopicRunStatus.planning,
            "planning",
            "Preparing focused search queries.",
            phase="crawl",
            percent=3,
        )
        plan = run.query_plan
        if plan is None:
            plan = query_planner.build_query_plan(run)
            db.add(plan)
            db.flush()
            run.query_plan_id = plan.id
        append_audit(run, "planning", "succeeded", details={"queryCount": len(plan.expanded_queries or [])})
        _checkpoint_progress(
            db,
            run,
            phase="crawl",
            stage="planning",
            percent=10,
            message="Search queries are ready.",
            details={"queryCount": len(plan.expanded_queries or [])},
        )

        source_types = _requested_source_types(run)
        _set_status(
            run,
            TopicRunStatus.discovering_sources,
            "source_planning",
            "Applying source policy and evidence rules.",
            phase="crawl",
            percent=12,
        )
        candidate_source_plan = build_source_plan(
            run,
            requested_source_types=source_types,
        )
        source_plan = run.source_plan
        if source_plan is None:
            source_plan = candidate_source_plan
            db.add(source_plan)
            db.flush()
            run.source_plan_id = source_plan.id
        else:
            _update_source_plan(source_plan, candidate_source_plan)
        append_audit(
            run,
            "source_planning",
            "succeeded",
            details={
                "allowed": len(source_plan.allowed_source_ids),
                "blocked": len(source_plan.blocked_source_ids),
            },
        )
        _checkpoint_progress(
            db,
            run,
            phase="crawl",
            stage="source_planning",
            percent=18,
            message="Source policy plan is ready.",
            details={
                "allowed": len(source_plan.allowed_source_ids),
                "blocked": len(source_plan.blocked_source_ids),
            },
        )

        _set_status(
            run,
            TopicRunStatus.ingesting,
            "ingestion",
            "Checking registered sources.",
            phase="crawl",
            percent=20,
        )
        _checkpoint_progress(
            db,
            run,
            phase="crawl",
            stage="ingestion",
            percent=20,
            message="Checking registered sources.",
        )
        _run_ingestion(db, run, source_plan.allowed_source_ids)
        _bind_topic_records(db, run)
        _checkpoint_progress(
            db,
            run,
            phase="crawl",
            stage="ingestion",
            percent=30,
            message="Registered-source collection finished.",
        )

        # Remote connector calls run concurrently, while all source creation,
        # deduplication, and RawItem persistence stays on this thread/session.
        from app.services.ingestion.discovery_dispatcher import discover_for_topic_run

        filters = (run.topic_metadata or {}).get("filters", {})
        selected_categories = filters.get("sourceCategories") or []
        if selected_categories:
            _set_status(
                run,
                TopicRunStatus.discovering_sources,
                "discovery",
                "Searching selected public source categories.",
                phase="crawl",
                percent=32,
            )
            append_audit(
                run,
                "discovery",
                "started",
                details={"categories": selected_categories},
            )
            _checkpoint_progress(
                db,
                run,
                phase="crawl",
                stage="discovery",
                percent=32,
                message="Searching selected public source categories.",
                details={"categories": selected_categories},
            )
            queries: list[str] = [run.normalized_topic]
            if run.query_plan and run.query_plan.expanded_queries:
                queries.extend(run.query_plan.expanded_queries)

            def _on_discovery_progress(update: dict) -> None:
                total = max(1, int(update.get("totalTasks") or 1))
                completed = int(update.get("completedTasks") or 0)
                percent = 32 + round(53 * completed / total)
                _checkpoint_progress(
                    db,
                    run,
                    phase="crawl",
                    stage="discovery",
                    percent=percent,
                    message=(
                        f"Searched {completed} of {total} source queries; collected {int(update.get('itemsCreated') or 0)} new items."
                    ),
                    details=update,
                )
                _raise_if_cancelled(db, run)

            summary = discover_for_topic_run(
                db,
                topic_run=run,
                categories=selected_categories,
                queries=queries,
                per_query_limit=6,
                on_progress=_on_discovery_progress,
            )
            discovery_status = _record_discovery_outcome(run, summary)
            append_audit(run, "discovery", discovery_status, details=summary)

        _bind_topic_records(db, run)
        db.flush()
        db.expire(run, ["raw_items", "events", "claims"])
        _refresh_counts(run)
        crawl_status = TopicRunStatus.ingesting if run.raw_items_count > 0 else TopicRunStatus.partial_success
        run.status = crawl_status
        append_audit(
            run,
            "crawl",
            "succeeded" if run.raw_items_count > 0 else "partial",
            ("Collection is ready for analysis." if run.raw_items_count > 0 else "Collection finished without eligible source items."),
            {"rawItems": run.raw_items_count},
        )
        _checkpoint_progress(
            db,
            run,
            phase="crawl",
            stage="complete",
            percent=100,
            message=f"Collection complete: {run.raw_items_count} items are ready.",
        )
        db.refresh(run)
        return {"topicRun": topic_run_payload(run)}
    except TopicRunCancelled:
        db.rollback()
        run = topic_run_or_404(db, topic_run_id)
        return {"topicRun": topic_run_payload(run)}
    except Exception as exc:
        _record_pipeline_failure(db, topic_run_id, phase="crawl", exc=exc)
        raise


def analyze_topic_run(db: Session, topic_run_id: UUID) -> dict:
    """Phase 2: extract claims, score, cluster, build graph, generate report.

    Must be called after ``crawl_topic_run`` (or the legacy ``start_topic_run``).
    This is the LLM-heavy phase; the active provider is configured through
    trusted backend environment variables (``LLM_PROVIDER`` and its matching
    API-key variable). The settings API is intentionally read-only.
    """
    run = topic_run_or_404(db, topic_run_id)
    bound_raw_count = db.query(TopicRunRawItem).filter(TopicRunRawItem.topic_run_id == run.id).count()
    if bound_raw_count == 0:
        raise api_error(
            409,
            "ANALYZE_REQUIRES_CRAWL",
            "No RawItems bound to this TopicRun. Run crawl first.",
            {"status": run.status.value},
        )
    run = _claim_phase(
        db,
        topic_run_id,
        eligible_statuses={TopicRunStatus.ingesting},
        claimed_status=TopicRunStatus.extracting,
        error_code="TOPIC_RUN_ANALYSIS_ALREADY_STARTED",
        error_message=("TopicRun analysis is already active, complete, failed, or has not finished collection."),
    )

    try:
        run.error_message = None
        metadata = dict(run.topic_metadata or {})
        metadata["cancelRequested"] = False
        run.topic_metadata = metadata

        _set_status(
            run,
            TopicRunStatus.extracting,
            "extraction",
            "Extracting structured claims and evidence.",
            phase="analyze",
            percent=3,
        )
        _checkpoint_progress(
            db,
            run,
            phase="analyze",
            stage="extraction",
            percent=3,
            message="Preparing evidence extraction.",
        )

        def _on_extraction_progress(update: dict) -> None:
            total = max(1, int(update.get("total") or 1))
            completed = int(update.get("completed") or 0)
            percent = 5 + round(48 * completed / total)
            _checkpoint_progress(
                db,
                run,
                phase="analyze",
                stage="extraction",
                percent=percent,
                message=(f"Analyzed {completed} of {total} selected items ({int(update.get('skipped') or 0)} reused)."),
                details=update,
            )
            _raise_if_cancelled(db, run)

        _run_extraction(db, run, on_progress=_on_extraction_progress)
        _bind_topic_records(db, run)
        _checkpoint_progress(
            db,
            run,
            phase="analyze",
            stage="extraction",
            percent=55,
            message="Claims and evidence were extracted.",
        )

        _set_status(
            run,
            TopicRunStatus.scoring,
            "scoring",
            "Scoring topic events.",
            phase="analyze",
            percent=58,
        )
        _checkpoint_progress(
            db,
            run,
            phase="analyze",
            stage="scoring",
            percent=58,
            message="Scoring topic events.",
        )
        _run_scoring(db, run)
        _checkpoint_progress(
            db,
            run,
            phase="analyze",
            stage="scoring",
            percent=66,
            message="Event scoring is complete.",
        )

        _set_status(
            run,
            TopicRunStatus.clustering,
            "clustering",
            "Grouping related evidence.",
            phase="analyze",
            percent=68,
        )
        _checkpoint_progress(
            db,
            run,
            phase="analyze",
            stage="clustering",
            percent=68,
            message="Grouping related evidence.",
        )
        _run_clustering(db, run)
        _bind_topic_records(db, run)
        _checkpoint_progress(
            db,
            run,
            phase="analyze",
            stage="clustering",
            percent=75,
            message="Evidence grouping is complete.",
        )

        _set_status(
            run,
            TopicRunStatus.building_graph,
            "graph",
            "Building the topic evidence graph.",
            phase="analyze",
            percent=78,
        )
        _checkpoint_progress(
            db,
            run,
            phase="analyze",
            stage="graph",
            percent=78,
            message="Building the topic evidence graph.",
        )
        graph_run = _run_graph(db, run)
        _checkpoint_progress(
            db,
            run,
            phase="analyze",
            stage="graph",
            percent=86,
            message="Topic evidence graph is ready.",
        )

        _set_status(
            run,
            TopicRunStatus.generating_report,
            "report",
            "Generating the evidence-backed brief.",
            phase="analyze",
            percent=88,
        )
        report = build_report(run)
        db.add(report)
        db.flush()
        run.final_report_id = report.id
        _checkpoint_progress(
            db,
            run,
            phase="analyze",
            stage="report",
            percent=94,
            message="Evidence-backed brief is ready.",
        )

        _set_status(
            run,
            TopicRunStatus.evaluating,
            "evaluation",
            "Checking citations and evidence safety.",
            phase="analyze",
            percent=96,
        )
        evaluation = evaluate_topic_run(run)
        metadata = dict(run.topic_metadata or {})
        metadata["evaluation"] = evaluation
        run.topic_metadata = metadata

        db.flush()
        db.expire(run, ["raw_items", "events", "claims"])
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
        run.finished_at = utc_now()
        append_audit(
            run,
            "completed",
            run.status.value,
            "Analysis finished.",
            {"graphBuildRunId": str(graph_run.id) if graph_run else None},
        )
        _checkpoint_progress(
            db,
            run,
            phase="analyze",
            stage="complete",
            percent=100,
            message="Analysis complete.",
        )
        db.refresh(run)
        return {"topicRun": topic_run_payload(run)}
    except TopicRunCancelled:
        db.rollback()
        run = topic_run_or_404(db, topic_run_id)
        return {"topicRun": topic_run_payload(run)}
    except Exception as exc:
        _record_pipeline_failure(db, topic_run_id, phase="analyze", exc=exc)
        raise


def start_topic_run(db: Session, topic_run_id: UUID) -> dict:
    """Backwards-compatible end-to-end run: crawl + analyze in one call."""
    crawl_result = crawl_topic_run(db, topic_run_id)
    if (
        crawl_result["topicRun"]["status"]
        in {
            TopicRunStatus.failed,
            TopicRunStatus.cancelled,
        }
        or int(crawl_result["topicRun"].get("rawItemsCount") or 0) == 0
    ):
        return crawl_result
    return analyze_topic_run(db, topic_run_id)


def cancel_topic_run(db: Session, topic_run_id: UUID) -> dict:
    run = db.query(TopicRun).filter(TopicRun.id == topic_run_id).with_for_update().one_or_none()
    if run is None:
        raise api_error(
            404,
            "TOPIC_RUN_NOT_FOUND",
            "TopicRun was not found.",
            {"topicRunId": str(topic_run_id)},
        )
    if run.status in _TERMINAL_STATUSES:
        # Cancellation is idempotent and must never overwrite a completed or
        # otherwise terminal result during a reset/completion race.
        payload = topic_run_payload(run)
        db.rollback()
        return {"topicRun": payload}
    metadata = dict(run.topic_metadata or {})
    metadata["cancelRequested"] = True
    run.topic_metadata = metadata
    run.status = TopicRunStatus.cancelled
    run.finished_at = utc_now()
    run.error_message = _CANCELLED_MESSAGE
    append_audit(run, "cancel", "cancelled", run.error_message)
    current_progress = metadata.get("progress") or {}
    set_progress(
        run,
        phase=current_progress.get("phase") or "pipeline",
        stage="cancelled",
        percent=current_progress.get("percent") or 0,
        message=run.error_message,
        counts=_stored_counts(run),
    )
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
        "progress": metadata.get("progress"),
        "counts": _counts(run),
        "errors": [run.error_message] if run.error_message else [],
        "warnings": metadata.get("warnings") or [],
    }


def list_raw_items(db: Session, topic_run_id: UUID) -> dict:
    run = topic_run_or_404(db, topic_run_id)
    return {
        "topicRunId": run.id,
        "items": [raw_item_item(link.raw_item) for link in run.raw_items if raw_item_lineage_allowed(link.raw_item)],
    }


def list_events(db: Session, topic_run_id: UUID) -> dict:
    run = topic_run_or_404(db, topic_run_id)
    return {
        "topicRunId": run.id,
        "items": [
            event_list_item(link.event, *events_service._event_counts(link.event))
            for link in run.events
            if event_lineage_allowed(link.event)
        ],
    }


def list_claims(db: Session, topic_run_id: UUID) -> dict:
    run = topic_run_or_404(db, topic_run_id)
    return {"topicRunId": run.id, "items": [claim_item(link.claim) for link in run.claims if claim_lineage_allowed(link.claim)]}


def list_evidence(db: Session, topic_run_id: UUID) -> dict:
    run = topic_run_or_404(db, topic_run_id)
    claim_ids = [link.claim_id for link in run.claims]
    items = (
        [item for item in db.query(Evidence).filter(Evidence.claim_id.in_(claim_ids)).all() if evidence_lineage_allowed(item)]
        if claim_ids
        else []
    )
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
    return {
        "topicRunId": run.id,
        "graph": graph_payload(
            run.graph_view,
            topic_run_status=run.status.value,
        ),
    }


def get_graph_paths(db: Session, topic_run_id: UUID) -> dict:
    graph = get_graph(db, topic_run_id)["graph"]
    evidence_edges = [edge for edge in graph["edges"] if edge["type"].startswith("claim_")]
    return {
        "topicRunId": topic_run_id,
        "paths": [{"edges": evidence_edges, "nodes": graph["nodes"], "label": "topic_graph_paths"}] if evidence_edges else [],
    }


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


def graph_payload(
    graph_view,
    *,
    topic_run_status: str | None = None,
) -> dict:
    nodes = [
        {
            **node,
            "status": topic_run_status,
        }
        if topic_run_status is not None and node.get("id") == "topic" and node.get("type") == "topic"
        else dict(node)
        for node in graph_view.nodes_json
    ]
    return {
        "id": graph_view.id,
        "topicRunId": graph_view.topic_run_id,
        "graphBuildRunId": graph_view.graph_build_run_id,
        "nodes": nodes,
        "edges": graph_view.edges_json,
        "layout": graph_view.layout_json,
        "createdAt": graph_view.created_at,
    }


def _requested_source_types(run: TopicRun):
    values = (run.topic_metadata or {}).get("filters", {}).get("sourceTypes") or []
    return [SourceType(value) for value in values]


def _set_status(
    run: TopicRun,
    status: TopicRunStatus,
    stage: str,
    message: str,
    *,
    phase: str,
    percent: int,
) -> None:
    run.status = status
    append_audit(run, stage, "started", message)
    set_progress(
        run,
        phase=phase,
        stage=stage,
        percent=percent,
        message=message,
        counts=_stored_counts(run),
    )


def _stored_counts(run: TopicRun) -> dict:
    return {
        "rawItems": run.raw_items_count,
        "claims": run.claims_count,
        "evidence": run.evidence_count,
        "events": run.events_count,
        "graphNodes": run.graph_nodes_count,
        "graphEdges": run.graph_edges_count,
    }


def _checkpoint_progress(
    db: Session,
    run: TopicRun,
    *,
    phase: str,
    stage: str,
    percent: int,
    message: str,
    details: dict | None = None,
) -> None:
    _raise_if_cancelled(db, run)
    set_progress(
        run,
        phase=phase,
        stage=stage,
        percent=percent,
        message=message,
        counts=_stored_counts(run),
        details=details,
    )
    db.commit()
    db.refresh(run)


def _update_source_plan(target, candidate) -> None:
    """Refresh the one-per-run source plan without violating its unique key."""
    target.allowed_source_ids = candidate.allowed_source_ids
    target.blocked_source_ids = candidate.blocked_source_ids
    target.source_types = candidate.source_types
    target.policy_reasons = candidate.policy_reasons
    target.plan_metadata = candidate.plan_metadata


def _raise_if_cancelled(db: Session, run: TopicRun) -> None:
    """Read cancellation through a separate transaction before checkpoints.

    The pipeline session may hold an older JSON metadata snapshot. Reading the
    control flag independently prevents a progress commit from silently
    overwriting a cancellation submitted by another request.
    """
    bind = db.get_bind()
    if bind.dialect.name == "sqlite":
        # In-memory SQLite tests commonly share one physical connection;
        # opening and closing a second Session would roll back the caller's
        # uncommitted work on that same connection.
        current = run
        cancelled = bool(
            (current.topic_metadata or {}).get("cancelRequested")
            or current.status == TopicRunStatus.cancelled
            or (current.status == TopicRunStatus.failed and current.error_message == _CANCELLED_MESSAGE)
        )
    else:
        control_db = Session(bind=bind)
        try:
            current = control_db.get(TopicRun, run.id)
            cancelled = bool(
                current
                and (
                    (current.topic_metadata or {}).get("cancelRequested")
                    or current.status == TopicRunStatus.cancelled
                    or (current.status == TopicRunStatus.failed and current.error_message == _CANCELLED_MESSAGE)
                )
            )
        finally:
            control_db.close()
    if cancelled:
        raise TopicRunCancelled("TopicRun was cancelled.")


def _record_pipeline_failure(
    db: Session,
    topic_run_id: UUID,
    *,
    phase: str,
    exc: Exception,
) -> None:
    db.rollback()
    run = db.get(TopicRun, topic_run_id)
    if run is None:
        return
    metadata = run.topic_metadata or {}
    if metadata.get("cancelRequested"):
        return
    logger.error(
        "Topic run %s failed during %s",
        topic_run_id,
        phase,
        exc_info=(type(exc), exc, exc.__traceback__),
    )
    message = "Pipeline failed. Check backend logs for the internal error."
    if run.status == TopicRunStatus.failed and run.error_message == message:
        return
    run.status = TopicRunStatus.failed
    run.finished_at = utc_now()
    run.error_message = message
    append_audit(
        run,
        phase,
        "failed",
        message,
        {"exceptionType": exc.__class__.__name__},
    )
    set_progress(
        run,
        phase=phase,
        stage="failed",
        percent=(metadata.get("progress") or {}).get("percent") or 0,
        message=f"{phase.capitalize()} failed: {message}",
        counts=_stored_counts(run),
    )
    db.commit()


def _record_discovery_outcome(run: TopicRun, summary: dict) -> str:
    """Translate connector-level results into an honest, user-safe outcome."""
    if summary.get("write_blocked"):
        _warn(
            run,
            "Real-time external search is disabled in the backend configuration.",
        )
        return "blocked"

    total = int(summary.get("tasks_total") or 0)
    completed = int(summary.get("tasks_completed") or 0)
    items = int(summary.get("items_created") or 0)
    if total == 0:
        _warn(
            run,
            "None of the selected external search providers were available or configured.",
        )
        return "failed"
    if completed == 0:
        _warn(
            run,
            "No external search provider completed before the collection deadline.",
        )
        return "failed"
    if items == 0:
        _warn(
            run,
            "External search completed but returned no eligible results. Broaden the topic or source selection.",
        )
        return "partial"

    errors = summary.get("errors") or []
    non_benign_skips = []
    for skipped in summary.get("skipped") or []:
        reason = str(skipped.get("reason") or "").lower()
        if reason == "no items" or "item cap reached" in reason:
            continue
        non_benign_skips.append(skipped)
    if errors or completed < total or non_benign_skips or int(summary.get("item_error_count") or 0) > 0:
        _warn(
            run,
            "Some external search providers were unavailable, limited, or timed out; the collection contains partial results.",
        )
        return "partial"
    return "succeeded"


def _run_ingestion(db: Session, run: TopicRun, source_ids: list[str]) -> None:
    if not get_settings().real_ingestion_enabled:
        _warn(
            run,
            "REAL_INGESTION_ENABLED is false; registered-source and query discovery writes were skipped.",
        )
        append_audit(
            run,
            "ingestion",
            "blocked",
            "Real ingestion is disabled.",
            {"requiredFlag": "REAL_INGESTION_ENABLED"},
        )
        return
    if not source_ids:
        requested_types = (run.topic_metadata or {}).get("filters", {}).get("sourceTypes") or []
        if requested_types:
            _warn(run, "No policy-allowed registered sources are available for this topic.")
        else:
            append_audit(
                run,
                "ingestion",
                "skipped",
                "No registered source types were requested; continuing with query discovery.",
            )
        return
    source_uuids = [UUID(value) for value in source_ids]
    try:
        result = run_fetch_sources(
            db,
            source_ids=source_uuids,
            limit_per_source=5,
            dry_run=False,
        )
        append_audit(
            run,
            "ingestion",
            "succeeded",
            details={
                "pipelineRunId": str(result["pipelineRun"].id),
                "dryRun": False,
            },
        )
    except RealIngestionDisabledError as exc:
        _warn(run, "REAL_INGESTION_ENABLED is false; write ingestion was blocked.")
        append_audit(run, "ingestion", "blocked", details={"pipelineRunId": str(exc.pipeline_run_id)})


def _run_extraction(
    db: Session,
    run: TopicRun,
    *,
    on_progress: Callable[[dict], None] | None = None,
) -> None:
    auto_review_summary = auto_review_topic_raw_items(db, run)
    append_audit(run, "auto_review", "succeeded", details=auto_review_summary)
    # Query bindings directly — `run.raw_items` may be stale because
    # _bind_raw_item adds TopicRunRawItem via db.add() not via the relationship.
    from app.models import (  # local import to avoid cycle
        EventItem,
        ExtractionReviewItem,
        ExtractionReviewStatus,
        ExtractionReviewType,
        TopicRunRawItem,
    )
    from app.models.enums import EventStatus
    from app.services.extraction import admin_extraction_service

    bound_rows = (
        db.query(RawItem, TopicRunRawItem.relevance_score)
        .join(TopicRunRawItem, TopicRunRawItem.raw_item_id == RawItem.id)
        .filter(TopicRunRawItem.topic_run_id == run.id)
        .order_by(
            TopicRunRawItem.relevance_score.desc(),
            RawItem.published_at.desc(),
            RawItem.created_at.desc(),
        )
        .all()
    )
    all_raw_items = [row[0] for row in bound_rows]
    eligible_raw_items = [
        raw for raw in all_raw_items if raw.review_status.value in {"reviewed", "event_candidate_created", "attached_to_event"}
    ]
    relevance_queries = list(
        dict.fromkeys(
            [run.normalized_topic]
            + (run.query_plan.expanded_queries if run.query_plan else [])
        )
    )
    relevant_raw_items = [
        raw
        for raw in eligible_raw_items
        if _topic_relevance_match(
            [raw.title, raw.snippet, raw.raw_text],
            relevance_queries,
        )[0]
    ]
    # Do not turn a weak provider result into a claim merely because the
    # connector returned it. Keep every collected item visible, but extract
    # from topic-relevant items when at least one passes the local filter.
    if relevant_raw_items:
        if len(relevant_raw_items) < len(eligible_raw_items):
            append_audit(
                run,
                "extraction_relevance",
                "succeeded",
                details={
                    "selected": len(relevant_raw_items),
                    "eligible": len(eligible_raw_items),
                    "policy": "each query must independently meet its relevance threshold",
                },
            )
        eligible_raw_items = relevant_raw_items
    raw_items = _diverse_raw_item_sample(
        eligible_raw_items,
        limit=MAX_TOPIC_EXTRACTION_ITEMS,
    )
    if len(eligible_raw_items) > len(raw_items):
        _warn(
            run,
            (
                f"Analysis selected {len(raw_items)} of {len(eligible_raw_items)} "
                "eligible items to keep latency bounded; remaining items stay "
                "available in the collection."
            ),
        )
        append_audit(
            run,
            "extraction_selection",
            "capped",
            details={
                "selected": len(raw_items),
                "eligible": len(eligible_raw_items),
                "cap": MAX_TOPIC_EXTRACTION_ITEMS,
            },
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
    completed = 0
    skipped_existing = 0
    successful_raw_ids = {
        raw_id
        for (raw_id,) in (
            db.query(ExtractionRun.raw_item_id)
            .filter(
                ExtractionRun.raw_item_id.in_([raw.id for raw in raw_items]),
                ExtractionRun.status == PipelineRunStatus.succeeded,
            )
            .distinct()
            .all()
            if raw_items
            else []
        )
    }
    for raw in raw_items:
        if raw.id in successful_raw_ids:
            skipped_existing += 1
            completed += 1
            append_audit(
                run,
                "extraction",
                "reused",
                "Reused a completed extraction.",
                {"rawItemId": str(raw.id)},
            )
            if on_progress is not None:
                on_progress(
                    {
                        "completed": completed,
                        "total": len(raw_items),
                        "skipped": skipped_existing,
                        "rawItemId": str(raw.id),
                    }
                )
            continue
        try:
            extraction_run = run_extraction_for_raw_item(db, raw.id)
            extraction_run_ids.append(str(extraction_run.id))
            extraction_status = getattr(extraction_run, "status", PipelineRunStatus.succeeded)
            audit_status = (
                "succeeded"
                if extraction_status == PipelineRunStatus.succeeded
                else "partial"
                if extraction_status == PipelineRunStatus.partial
                else "failed"
            )
            append_audit(
                run,
                "extraction",
                audit_status,
                details={
                    "rawItemId": str(raw.id),
                    "extractionRunId": str(extraction_run.id),
                },
            )
        except Exception as exc:  # noqa: BLE001
            append_audit(run, "extraction", "skipped", str(exc), {"rawItemId": str(raw.id)})
        finally:
            completed += 1
            if on_progress is not None:
                on_progress(
                    {
                        "completed": completed,
                        "total": len(raw_items),
                        "skipped": skipped_existing,
                        "rawItemId": str(raw.id),
                    }
                )

    if not raw_items and on_progress is not None:
        on_progress({"completed": 0, "total": 0, "skipped": 0})

    # Auto-approve extraction review items from any RawItem bound to this
    # TopicRun that was either freshly auto-reviewed this run OR was already
    # marked reviewed/event_candidate_created/attached_to_event upstream.
    # Order matters: entities first (claims may reference them), then claims,
    # then evidence_link/evidence_gap which depend on the resulting Claim rows.
    eligible_raw_ids = [raw.id for raw in raw_items]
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
            admin_extraction_service.approve_review_item(db, item.id, reviewer_notes="auto_approved by topic pipeline (trusted source)")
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
    event_ids = [event_id for (event_id,) in (db.query(TopicRunEvent.event_id).filter(TopicRunEvent.topic_run_id == run.id).all())]
    for event_id in event_ids:
        try:
            recompute_event(db, event_id)
        except Exception as exc:  # noqa: BLE001
            append_audit(
                run,
                "scoring",
                "skipped",
                str(exc),
                {"eventId": str(event_id)},
            )


def _run_clustering(db: Session, run: TopicRun) -> None:
    try:
        clustering_run = run_clustering(db, limit=200)
        append_audit(run, "clustering", "succeeded", details={"clusteringRunId": str(clustering_run.id)})
    except Exception as exc:  # noqa: BLE001
        append_audit(run, "clustering", "skipped", str(exc))


def _run_graph(
    db: Session,
    run: TopicRun,
    *,
    rebuild_global_graph: bool = False,
) -> GraphBuildRun | None:
    graph_run = None
    if rebuild_global_graph:
        try:
            graph_run = build_graph(db)
        except Exception as exc:  # noqa: BLE001
            append_audit(run, "graph_build", "skipped", str(exc))
    else:
        append_audit(
            run,
            "global_graph_build",
            "deferred",
            "Topic analysis builds its scoped graph without rebuilding every global graph record.",
        )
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
    relevance_queries = list(dict.fromkeys([run.normalized_topic] + queries))
    allowed_source_ids = {UUID(value) for value in (run.source_plan.allowed_source_ids if run.source_plan else [])}
    bound_raw_ids = {
        raw_item_id for (raw_item_id,) in (db.query(TopicRunRawItem.raw_item_id).filter(TopicRunRawItem.topic_run_id == run.id).all())
    }
    bound_claim_ids = {claim_id for (claim_id,) in (db.query(TopicRunClaim.claim_id).filter(TopicRunClaim.topic_run_id == run.id).all())}
    bound_event_ids = {event_id for (event_id,) in (db.query(TopicRunEvent.event_id).filter(TopicRunEvent.topic_run_id == run.id).all())}

    # An empty allowlist is an explicit deny-all result, not "no filter".
    # Query-discovery records are already bound directly by the dispatcher.
    if allowed_source_ids:
        raw_query = db.query(RawItem).filter(
            RawItem.data_origin == DataOrigin.real_ingestion,
            RawItem.source_id.in_(allowed_source_ids),
        )
        for raw in raw_query.all():
            score, matched = _text_match_score(
                [raw.title, raw.snippet, raw.raw_text, raw.url],
                queries,
            )
            if score:
                _bind_raw_item(
                    db,
                    run,
                    raw,
                    score,
                    matched,
                    known_ids=bound_raw_ids,
                )
    # Structured records must be descendants of this run's RawItems. Text
    # similarity alone is not lineage: scanning every global Claim/Event by
    # keywords can leak stale or another user's records into a fresh run.
    if bound_raw_ids:
        scoped_claims = (
            db.query(Claim).join(Evidence, Evidence.claim_id == Claim.id).filter(Evidence.raw_item_id.in_(bound_raw_ids)).distinct().all()
        )
        for claim in scoped_claims:
            if not claim_lineage_allowed(claim):
                continue
            score, matched = _topic_relevance_match(
                [claim.text, claim.event.title, claim.event.summary],
                relevance_queries,
            )
            if not score:
                continue
            _bind_claim(
                db,
                run,
                claim,
                max(score, 70),
                matched or "evidence descends from a bound RawItem",
                known_ids=bound_claim_ids,
            )
            _bind_event(
                db,
                run,
                claim.event,
                max(score, 65),
                "topic claim has evidence from a bound RawItem",
                known_ids=bound_event_ids,
            )

        scoped_event_ids = {
            event_id for (event_id,) in (db.query(EventItem.event_id).filter(EventItem.raw_item_id.in_(bound_raw_ids)).distinct().all())
        }
        if scoped_event_ids:
            for event in db.query(Event).filter(Event.id.in_(scoped_event_ids)).all():
                if not event_lineage_allowed(event):
                    continue
                score, matched = _text_match_score(
                    [event.title, event.summary, event.category],
                    queries,
                )
                _bind_event(
                    db,
                    run,
                    event,
                    max(score, 65),
                    (f"matched query {matched}" if matched else "event descends from a bound RawItem"),
                    known_ids=bound_event_ids,
                )
    db.flush()
    db.expire(run, ["raw_items", "events", "claims"])
    _refresh_counts(run)


def _bind_raw_item(
    db: Session,
    run: TopicRun,
    raw: RawItem,
    score: float,
    query: str,
    *,
    known_ids: set[UUID] | None = None,
) -> None:
    if not raw_item_lineage_allowed(raw):
        return
    if known_ids is not None and raw.id in known_ids:
        return
    existing = db.query(TopicRunRawItem).filter(TopicRunRawItem.topic_run_id == run.id, TopicRunRawItem.raw_item_id == raw.id).first()
    if existing is None:
        db.add(
            TopicRunRawItem(topic_run_id=run.id, raw_item_id=raw.id, source_id=raw.source_id, relevance_score=score, discovery_query=query)
        )
        db.flush()
    if known_ids is not None:
        known_ids.add(raw.id)


def _bind_claim(
    db: Session,
    run: TopicRun,
    claim: Claim,
    score: float,
    reason: str,
    *,
    known_ids: set[UUID] | None = None,
) -> None:
    if not claim_lineage_allowed(claim):
        return
    if known_ids is not None and claim.id in known_ids:
        return
    existing = db.query(TopicRunClaim).filter(TopicRunClaim.topic_run_id == run.id, TopicRunClaim.claim_id == claim.id).first()
    if existing is None:
        db.add(TopicRunClaim(topic_run_id=run.id, claim_id=claim.id, relevance_score=score, reason=reason))
        db.flush()
    if known_ids is not None:
        known_ids.add(claim.id)


def _bind_event(
    db: Session,
    run: TopicRun,
    event: Event,
    score: float,
    reason: str,
    *,
    known_ids: set[UUID] | None = None,
) -> None:
    if not event_lineage_allowed(event):
        return
    if known_ids is not None and event.id in known_ids:
        return
    existing = db.query(TopicRunEvent).filter(TopicRunEvent.topic_run_id == run.id, TopicRunEvent.event_id == event.id).first()
    if existing is None:
        db.add(TopicRunEvent(topic_run_id=run.id, event_id=event.id, relevance_score=score, reason=reason))
        db.flush()
    if known_ids is not None:
        known_ids.add(event.id)


def _diverse_raw_item_sample(
    raw_items: list[RawItem],
    *,
    limit: int,
) -> list[RawItem]:
    """Prefer source diversity before filling the remaining analysis budget."""
    if len(raw_items) <= limit:
        return raw_items
    selected: list[RawItem] = []
    selected_ids: set[UUID] = set()
    seen_sources: set[UUID] = set()
    for raw in raw_items:
        if raw.source_id in seen_sources:
            continue
        selected.append(raw)
        selected_ids.add(raw.id)
        seen_sources.add(raw.source_id)
        if len(selected) >= limit:
            return selected
    for raw in raw_items:
        if raw.id in selected_ids:
            continue
        selected.append(raw)
        if len(selected) >= limit:
            break
    return selected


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


def _minimum_topic_match_score(topic: str) -> int:
    """Require multiple matching terms unless the query has one meaningful term."""
    terms = {
        term.lower()
        for term in re.findall(r"[\w-]+", topic)
        if len(term) > 3
    }
    return 65 if len(terms) >= 2 else 55


def _topic_relevance_match(
    values: list[str | None],
    queries: list[str],
) -> tuple[float, str | None]:
    """Return the best independently qualifying multilingual query match."""
    best_score = 0.0
    best_match: str | None = None
    for query in queries:
        score, matched = _text_match_score(values, [query])
        if score >= _minimum_topic_match_score(query) and score > best_score:
            best_score = score
            best_match = matched or query
    return best_score, best_match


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
    bounded_message = message[:500]
    if bounded_message not in warnings:
        warnings.append(bounded_message)
    metadata["warnings"] = warnings[-20:]
    run.topic_metadata = metadata
