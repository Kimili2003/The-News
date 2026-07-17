from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.api.errors import api_error
from app.api.schemas import FetchSourcesRequest, PipelineRunListResponse, PipelineRunResponse
from app.api.serializers import pipeline_run_item
from app.models import PipelineRun
from app.services.data_origin_guard import RealIngestionDisabledError
from app.services.ingestion import ingestion_runner

router = APIRouter(prefix="/admin/jobs", tags=["admin-jobs"])


def _not_implemented() -> None:
    raise api_error(
        501,
        "NOT_IMPLEMENTED",
        "This pipeline job is not implemented in the current phase.",
        {"phase": "future_ingestion_pipeline"},
    )


@router.post("/fetch-sources", response_model=PipelineRunResponse)
def fetch_sources_job(payload: FetchSourcesRequest | None = None, db: Session = Depends(get_db)) -> dict:
    request = payload or FetchSourcesRequest()
    try:
        run = ingestion_runner.run_fetch_sources(
            db,
            source_ids=request.sourceIds,
            limit_per_source=request.limitPerSource,
            dry_run=request.dryRun,
        )["pipelineRun"]
    except RealIngestionDisabledError as exc:
        raise api_error(
            403,
            "REAL_INGESTION_DISABLED",
            "Set REAL_INGESTION_ENABLED=true to allow fetch-sources to write RawItems, or use dryRun.",
            {"pipelineRunId": str(exc.pipeline_run_id), "dryRunEndpoint": "/api/admin/jobs/fetch-sources/dry-run"},
        ) from exc
    return {"pipelineRun": pipeline_run_item(run)}


@router.post("/fetch-sources/dry-run", response_model=PipelineRunResponse)
def fetch_sources_dry_run(payload: FetchSourcesRequest | None = None, db: Session = Depends(get_db)) -> dict:
    request = payload or FetchSourcesRequest()
    return {
        "pipelineRun": pipeline_run_item(
            ingestion_runner.run_fetch_sources(
                db,
                source_ids=request.sourceIds,
                limit_per_source=request.limitPerSource,
                dry_run=True,
            )["pipelineRun"]
        )
    }


@router.post("/cluster-events")
def cluster_events_job() -> None:
    _not_implemented()


@router.post("/extract-claims")
def extract_claims_job() -> None:
    _not_implemented()


@router.get("/{job_id}", response_model=PipelineRunResponse)
def get_job(job_id: UUID, db: Session = Depends(get_db)) -> dict:
    run = db.get(PipelineRun, job_id)
    if run is None:
        raise api_error(404, "PIPELINE_RUN_NOT_FOUND", "Pipeline run was not found.", {"jobId": str(job_id)})
    return {"pipelineRun": pipeline_run_item(run)}


pipeline_router = APIRouter(prefix="/admin/pipeline-runs", tags=["admin-pipeline-runs"])
ingestion_router = APIRouter(prefix="/admin/ingestion", tags=["admin-ingestion"])


@pipeline_router.get("", response_model=PipelineRunListResponse)
def list_pipeline_runs(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> dict:
    query = db.query(PipelineRun)
    total = query.count()
    runs = query.order_by(PipelineRun.created_at.desc()).offset(offset).limit(limit).all()
    return {"items": [pipeline_run_item(run) for run in runs], "limit": limit, "offset": offset, "total": total}


@pipeline_router.get("/{run_id}", response_model=PipelineRunResponse)
def get_pipeline_run(run_id: UUID, db: Session = Depends(get_db)) -> dict:
    run = db.get(PipelineRun, run_id)
    if run is None:
        raise api_error(404, "PIPELINE_RUN_NOT_FOUND", "Pipeline run was not found.", {"pipelineRunId": str(run_id)})
    return {"pipelineRun": pipeline_run_item(run)}


@ingestion_router.get("/dry-runs", response_model=PipelineRunListResponse)
def list_ingestion_dry_runs(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> dict:
    runs = [
        run
        for run in db.query(PipelineRun).order_by(PipelineRun.created_at.desc()).all()
        if (run.parameters or {}).get("dryRun") is True
    ]
    total = len(runs)
    return {"items": [pipeline_run_item(run) for run in runs[offset : offset + limit]], "limit": limit, "offset": offset, "total": total}


@ingestion_router.get("/dry-runs/{run_id}", response_model=PipelineRunResponse)
def get_ingestion_dry_run(run_id: UUID, db: Session = Depends(get_db)) -> dict:
    run = db.get(PipelineRun, run_id)
    if run is None or not (run.parameters or {}).get("dryRun"):
        raise api_error(404, "INGESTION_DRY_RUN_NOT_FOUND", "Ingestion dry-run was not found.", {"dryRunId": str(run_id)})
    return {"pipelineRun": pipeline_run_item(run)}
