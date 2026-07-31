from urllib.parse import urlsplit
from uuid import UUID

from sqlalchemy.orm import Session

from app.models import IngestionMethod, PipelineRunStatus, PipelineStepStatus, Source, SourceType
from app.services.data_origin_guard import RealIngestionDisabledError, ensure_real_ingestion_write_enabled, production_data_guard_enabled
from app.services.ingestion import (
    arxiv_connector,
    github_releases_connector,
    hackernews_connector,
    normalizer,
    pipeline_logger,
    reddit_connector,
    rss_connector,
    sanitizer,
)
from app.services.ingestion.source_policy_guard import evaluate_source_for_ingestion


def _connector_for(source: Source):
    url = (source.url or "").lower()
    host = (urlsplit(url).hostname or "").lower()
    method = source.registry.ingestion_method if source.registry else IngestionMethod.unknown
    # A broad SourceType or generic "api" flag is not enough to select a
    # provider-specific connector. Misrouting an arbitrary academic API into
    # arXiv (or any forum into Hacker News) can send the wrong URL/query to a
    # third party and produce misleading provenance. Until Source has an
    # explicit connector identifier, require a recognizable provider host.
    if host == "reddit.com" or host.endswith(".reddit.com"):
        return reddit_connector.fetch, "reddit"
    if source.source_type == SourceType.github and host in {
        "github.com",
        "www.github.com",
        "api.github.com",
    }:
        return github_releases_connector.fetch, "github_releases"
    if source.source_type == SourceType.academic and (host == "arxiv.org" or host.endswith(".arxiv.org")):
        return arxiv_connector.fetch, "arxiv"
    if source.source_type == SourceType.forum and (host == "hacker-news.firebaseio.com" or host == "news.ycombinator.com"):
        return hackernews_connector.fetch, "hackernews"
    if method == IngestionMethod.rss:
        return rss_connector.fetch, "rss"
    return None, "unsupported_connector"


def _apply_real_source_scope(query):
    if production_data_guard_enabled():
        return query.filter(~Source.name.like("[DEV SEED]%"))
    return query


def run_fetch_sources(
    db: Session,
    *,
    source_ids: list[UUID] | None = None,
    limit_per_source: int = 10,
    dry_run: bool = False,
) -> dict:
    parameters = {
        "sourceIds": [str(source_id) for source_id in source_ids] if source_ids else None,
        "limitPerSource": limit_per_source,
        "dryRun": dry_run,
    }
    run = pipeline_logger.create_run(db, parameters=parameters)
    if not dry_run:
        try:
            ensure_real_ingestion_write_enabled(run.id)
        except RealIngestionDisabledError:
            run.status = PipelineRunStatus.failed
            run.error_message = "REAL_INGESTION_ENABLED must be true before fetch-sources can write RawItems."
            pipeline_logger.log_step(
                db,
                run,
                step_name="real_ingestion_write_guard",
                status=PipelineStepStatus.failed,
                error_count=1,
                message="real_ingestion_disabled",
                details={"dryRunAvailable": True, "requiredFlag": "REAL_INGESTION_ENABLED"},
            )
            db.commit()
            raise
    query = db.query(Source)
    if source_ids:
        query = query.filter(Source.id.in_(source_ids))
    else:
        query = _apply_real_source_scope(query)
    sources = query.order_by(Source.created_at.asc()).all()
    pipeline_logger.start_run(db, run, source_count=len(sources))

    for source in sources:
        decision = evaluate_source_for_ingestion(source)
        if not decision.allowed:
            run.skipped_count += 1
            pipeline_logger.log_step(
                db,
                run,
                step_name="source_policy_guard",
                status=PipelineStepStatus.skipped,
                source_id=source.id,
                message=decision.reason,
                details={
                    "ingestionMethod": decision.ingestion_method.value if decision.ingestion_method else None,
                    "tosRiskLevel": decision.tos_risk_level.value if decision.tos_risk_level else None,
                },
            )
            continue

        if not source.url:
            run.skipped_count += 1
            pipeline_logger.log_step(
                db,
                run,
                step_name="fetch",
                status=PipelineStepStatus.skipped,
                source_id=source.id,
                message="source_url_missing",
            )
            continue

        connector, connector_name = _connector_for(source)
        if connector is None:
            run.skipped_count += 1
            pipeline_logger.log_step(
                db,
                run,
                step_name="fetch",
                status=PipelineStepStatus.skipped,
                source_id=source.id,
                message=connector_name,
            )
            continue

        try:
            result = connector(source.url, limit=limit_per_source)
        except Exception as exc:  # noqa: BLE001 - connector failures must not crash the whole run.
            run.failed_count += 1
            pipeline_logger.log_step(
                db,
                run,
                step_name="fetch",
                status=PipelineStepStatus.failed,
                source_id=source.id,
                error_count=1,
                message=sanitizer.exception_category(
                    exc,
                    operation="connector_failed",
                ),
                details={
                    "connector": connector_name,
                    "sourceUrl": sanitizer.sanitize_url_for_diagnostics(source.url),
                },
            )
            continue

        if result.skipped:
            run.skipped_count += 1
            pipeline_logger.log_step(
                db,
                run,
                step_name="fetch",
                status=PipelineStepStatus.skipped,
                source_id=source.id,
                message=sanitizer.sanitize_diagnostic_message(result.message),
                details={"connector": connector_name},
            )
            continue

        run.fetched_count += len(result.items)
        pipeline_logger.log_step(
            db,
            run,
            step_name="fetch",
            status=PipelineStepStatus.succeeded,
            source_id=source.id,
            output_count=len(result.items),
            details={"connector": connector_name},
        )

        inserted = 0
        duplicates = 0
        malformed = 0
        for item in result.items:
            try:
                with db.begin_nested():
                    if dry_run:
                        analysis = normalizer.analyze_fetched_item(db, source=source, item=item)
                        was_inserted = analysis["duplicateRawItem"] is None
                        duplicate_reason = None if was_inserted else "exact_duplicate"
                    else:
                        _, was_inserted, duplicate_reason = normalizer.normalize_and_store(
                            db, source=source, item=item, pipeline_run_id=run.id
                        )
            except Exception as exc:  # noqa: BLE001 - malformed connector items must not crash the whole run.
                malformed += 1
                run.failed_count += 1
                message = (
                    sanitizer.sanitize_diagnostic_message(str(exc))
                    if isinstance(exc, normalizer.NormalizationError)
                    else sanitizer.exception_category(
                        exc,
                        operation="normalization_failed",
                    )
                )
                pipeline_logger.log_step(
                    db,
                    run,
                    step_name="normalize",
                    status=PipelineStepStatus.failed,
                    source_id=source.id,
                    input_count=1,
                    error_count=1,
                    message=message,
                    details={
                        "connector": connector_name,
                        "itemTitle": getattr(item, "title", None),
                        "itemUrl": sanitizer.sanitize_url_for_diagnostics(getattr(item, "url", None)),
                    },
                )
                continue
            if was_inserted:
                inserted += 1
                if not dry_run:
                    run.inserted_count += 1
            else:
                duplicates += 1
                run.duplicate_count += 1
                pipeline_logger.log_step(
                    db,
                    run,
                    step_name="deduplicate",
                    status=PipelineStepStatus.skipped,
                    source_id=source.id,
                    input_count=1,
                    message=duplicate_reason,
                )

        pipeline_logger.log_step(
            db,
            run,
            step_name="normalize",
            status=PipelineStepStatus.succeeded,
            source_id=source.id,
            input_count=len(result.items),
            output_count=inserted,
            error_count=malformed,
            details={
                "duplicateCount": duplicates,
                "malformedCount": malformed,
                "dryRun": dry_run,
                "wouldInsertCount": inserted if dry_run else None,
            },
        )

    pipeline_logger.finish_run(db, run)
    db.commit()
    db.refresh(run)
    return {"pipelineRun": run}
