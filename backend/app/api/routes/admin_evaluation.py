from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.api.errors import api_error
from app.core.time import utc_now
from app.models import (
    DataOrigin,
    EvaluationResult,
    EvaluationRun,
    EvaluationSample,
    PipelineRun,
    PipelineRunStatus,
    QAFinding,
    QAFindingCategory,
    QAFindingSeverity,
    QAFindingStatus,
    RawItem,
    RealDataTrial,
    Source,
)
from app.services.evaluation.evaluation_report_builder import (
    build_metrics,
    build_metrics_summary,
    finding_payload,
    real_data_trial_payload,
    result_payload,
    run_payload,
    sample_payload,
)
from app.services.evaluation.evaluation_runner import evaluate_sample, run_audit, run_evaluation, run_manual_review
from app.services.evaluation.evaluation_sampler import EvaluationSampler
from app.services.evaluation.evaluation_schemas import (
    EvaluationMetricsResponse,
    EvaluationMetricsSummaryResponse,
    EvaluationResultListResponse,
    EvaluationResultResponse,
    EvaluationReviewRequest,
    EvaluationRunListResponse,
    EvaluationRunRequest,
    EvaluationRunResponse,
    EvaluationSampleListResponse,
    EvaluationSamplePatchRequest,
    EvaluationSampleResponse,
    QAFindingListResponse,
    QAFindingPatchRequest,
    QAFindingResponse,
    RealDataTrialListResponse,
    RealDataTrialRequest,
    RealDataTrialResponse,
    SampleGenerateRequest,
    SampleGenerationResponse,
)

router = APIRouter(prefix="/admin/evaluation", tags=["admin-evaluation"])
qa_router = APIRouter(prefix="/admin/qa", tags=["admin-qa"])


@router.post("/runs", response_model=EvaluationRunResponse)
def create_evaluation_run(payload: EvaluationRunRequest, db: Session = Depends(get_db)) -> dict:
    run = run_evaluation(db, run_type=payload.runType, sample_limit=payload.sampleLimit)
    db.commit()
    db.refresh(run)
    return {"evaluationRun": run_payload(run)}


@router.get("/runs", response_model=EvaluationRunListResponse)
def list_evaluation_runs(
    limit: int = Query(default=20, ge=1, le=100), offset: int = Query(default=0, ge=0), db: Session = Depends(get_db)
) -> dict:
    query = db.query(EvaluationRun)
    total = query.count()
    runs = query.order_by(EvaluationRun.started_at.desc()).offset(offset).limit(limit).all()
    return {"items": [run_payload(run) for run in runs], "limit": limit, "offset": offset, "total": total}


@router.get("/runs/{run_id}", response_model=EvaluationRunResponse)
def get_evaluation_run(run_id: UUID, db: Session = Depends(get_db)) -> dict:
    run = db.get(EvaluationRun, run_id)
    if run is None:
        raise api_error(404, "EVALUATION_RUN_NOT_FOUND", "Evaluation run was not found.", {"evaluationRunId": str(run_id)})
    return {"evaluationRun": run_payload(run)}


@router.post("/samples/generate", response_model=SampleGenerationResponse)
def generate_samples(payload: SampleGenerateRequest, db: Session = Depends(get_db)) -> dict:
    samples, explanation = EvaluationSampler(db, data_origin=payload.dataOrigin, real_only=payload.realOnly).generate(
        sample_types=payload.sampleTypes, limit=payload.limit
    )
    db.commit()
    return {"items": [sample_payload(sample) for sample in samples], "explanation": explanation}


def _average_metric(db: Session, metric_names: list[str]) -> float:
    rows = db.query(EvaluationResult).filter(EvaluationResult.metric_name.in_(metric_names)).all()
    if not rows:
        return 0.0
    return sum(float(row.score) for row in rows) / len(rows)


@router.post("/real-data-trial", response_model=RealDataTrialResponse)
def create_real_data_trial(payload: RealDataTrialRequest | None = None, db: Session = Depends(get_db)) -> dict:
    request = payload or RealDataTrialRequest()
    latest_fetch = db.query(PipelineRun).order_by(PipelineRun.created_at.desc()).first()
    fetched = latest_fetch.fetched_count if latest_fetch else 0
    duplicates = latest_fetch.duplicate_count if latest_fetch else 0
    duplicate_rate = (duplicates / fetched) if fetched else 0
    critical_findings = (
        db.query(QAFinding).filter(QAFinding.status == QAFindingStatus.open, QAFinding.severity == QAFindingSeverity.critical).count()
    )
    trial = RealDataTrial(
        status=PipelineRunStatus.succeeded,
        started_at=utc_now(),
        finished_at=utc_now(),
        source_count=len(request.sourceIds) if request.sourceIds else db.query(Source).count(),
        raw_items_inserted=db.query(RawItem).filter(RawItem.data_origin == DataOrigin.real_ingestion).count(),
        duplicate_rate=duplicate_rate,
        extraction_sample_count=db.query(EvaluationSample).filter(EvaluationSample.evidence_id.isnot(None)).count(),
        claim_support_accuracy=_average_metric(db, ["claim_support_accuracy"]),
        citation_correctness=_average_metric(db, ["citation_correctness"]),
        unsupported_inference_rate=_average_metric(db, ["unsupported_inference_rate", "unsupported_claim_rate", "unsupported_answer_rate"]),
        community_signal_as_fact_count=db.query(QAFinding)
        .filter(QAFinding.category == QAFindingCategory.community_signal_as_fact, QAFinding.status == QAFindingStatus.open)
        .count(),
        fake_graph_path_count=db.query(QAFinding)
        .filter(QAFinding.category == QAFindingCategory.graph_path_invalid, QAFinding.status == QAFindingStatus.open)
        .count(),
        ask_ai_unsupported_answer_count=db.query(QAFinding)
        .filter(QAFinding.category == QAFindingCategory.ask_hallucination, QAFinding.status == QAFindingStatus.open)
        .count(),
        critical_findings_count=critical_findings,
        trial_metadata={
            "sampleLimit": request.sampleLimit,
            "sourceIds": [str(source_id) for source_id in request.sourceIds],
            "notes": "Metrics are computed from persisted real-ingestion records, evaluation results, and open QA findings.",
            **(request.metadata or {}),
        },
    )
    db.add(trial)
    db.commit()
    db.refresh(trial)
    return {"trial": real_data_trial_payload(trial)}


@router.get("/real-data-trials", response_model=RealDataTrialListResponse)
def list_real_data_trials(
    limit: int = Query(default=20, ge=1, le=100), offset: int = Query(default=0, ge=0), db: Session = Depends(get_db)
) -> dict:
    query = db.query(RealDataTrial)
    total = query.count()
    trials = query.order_by(RealDataTrial.started_at.desc()).offset(offset).limit(limit).all()
    return {"items": [real_data_trial_payload(trial) for trial in trials], "limit": limit, "offset": offset, "total": total}


@router.get("/real-data-trials/{trial_id}", response_model=RealDataTrialResponse)
def get_real_data_trial(trial_id: UUID, db: Session = Depends(get_db)) -> dict:
    trial = db.get(RealDataTrial, trial_id)
    if trial is None:
        raise api_error(404, "REAL_DATA_TRIAL_NOT_FOUND", "Real-data trial was not found.", {"trialId": str(trial_id)})
    return {"trial": real_data_trial_payload(trial)}


@router.get("/samples", response_model=EvaluationSampleListResponse)
def list_samples(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> dict:
    query = db.query(EvaluationSample)
    total = query.count()
    samples = query.order_by(EvaluationSample.created_at.desc()).offset(offset).limit(limit).all()
    return {"items": [sample_payload(sample) for sample in samples], "limit": limit, "offset": offset, "total": total}


@router.get("/samples/{sample_id}", response_model=EvaluationSampleResponse)
def get_sample(sample_id: UUID, db: Session = Depends(get_db)) -> dict:
    sample = db.get(EvaluationSample, sample_id)
    if sample is None:
        raise api_error(404, "EVALUATION_SAMPLE_NOT_FOUND", "Evaluation sample was not found.", {"sampleId": str(sample_id)})
    return {"sample": sample_payload(sample)}


@router.patch("/samples/{sample_id}", response_model=EvaluationSampleResponse)
def patch_sample(sample_id: UUID, payload: EvaluationSamplePatchRequest, db: Session = Depends(get_db)) -> dict:
    sample = db.get(EvaluationSample, sample_id)
    if sample is None:
        raise api_error(404, "EVALUATION_SAMPLE_NOT_FOUND", "Evaluation sample was not found.", {"sampleId": str(sample_id)})
    if payload.status is not None:
        sample.status = payload.status
        if payload.status in {"reviewed", "passed", "failed", "needs_fix", "ignored"}:
            sample.reviewed_at = utc_now()
    if payload.assignedTo is not None:
        sample.assigned_to = payload.assignedTo
    if payload.metadata is not None:
        sample.sample_metadata = payload.metadata
    db.commit()
    db.refresh(sample)
    return {"sample": sample_payload(sample)}


@router.post("/samples/{sample_id}/review", response_model=EvaluationResultResponse)
def review_sample(sample_id: UUID, payload: EvaluationReviewRequest, db: Session = Depends(get_db)) -> dict:
    sample = db.get(EvaluationSample, sample_id)
    if sample is None:
        raise api_error(404, "EVALUATION_SAMPLE_NOT_FOUND", "Evaluation sample was not found.", {"sampleId": str(sample_id)})
    result = run_manual_review(
        db,
        sample,
        metric_name=payload.metricName,
        score=payload.score,
        passed=payload.passed,
        notes=payload.notes,
        metadata=payload.metadata,
    )
    sample.status = payload.status
    db.commit()
    db.refresh(result)
    return {"result": result_payload(result)}


@router.post("/samples/{sample_id}/evaluate", response_model=EvaluationResultListResponse)
def evaluate_one_sample(sample_id: UUID, db: Session = Depends(get_db)) -> dict:
    sample = db.get(EvaluationSample, sample_id)
    if sample is None:
        raise api_error(404, "EVALUATION_SAMPLE_NOT_FOUND", "Evaluation sample was not found.", {"sampleId": str(sample_id)})
    results = evaluate_sample(db, sample)
    db.commit()
    return {"items": [result_payload(result) for result in results], "limit": len(results), "offset": 0, "total": len(results)}


@router.get("/results", response_model=EvaluationResultListResponse)
def list_results(limit: int = Query(default=20, ge=1, le=100), offset: int = Query(default=0, ge=0), db: Session = Depends(get_db)) -> dict:
    query = db.query(EvaluationResult)
    total = query.count()
    results = query.order_by(EvaluationResult.created_at.desc()).offset(offset).limit(limit).all()
    return {"items": [result_payload(result) for result in results], "limit": limit, "offset": offset, "total": total}


@router.get("/results/{result_id}", response_model=EvaluationResultResponse)
def get_result(result_id: UUID, db: Session = Depends(get_db)) -> dict:
    result = db.get(EvaluationResult, result_id)
    if result is None:
        raise api_error(404, "EVALUATION_RESULT_NOT_FOUND", "Evaluation result was not found.", {"resultId": str(result_id)})
    return {"result": result_payload(result)}


@router.get("/metrics", response_model=EvaluationMetricsResponse)
def metrics(db: Session = Depends(get_db)) -> dict:
    return {"metrics": build_metrics(db)}


@router.get("/metrics/summary", response_model=EvaluationMetricsSummaryResponse)
def metrics_summary(db: Session = Depends(get_db)) -> dict:
    return {"summary": build_metrics_summary(db)}


@qa_router.get("/findings", response_model=QAFindingListResponse)
def list_findings(
    limit: int = Query(default=20, ge=1, le=100), offset: int = Query(default=0, ge=0), db: Session = Depends(get_db)
) -> dict:
    query = db.query(QAFinding)
    total = query.count()
    findings = query.order_by(QAFinding.created_at.desc()).offset(offset).limit(limit).all()
    return {"items": [finding_payload(finding) for finding in findings], "limit": limit, "offset": offset, "total": total}


@qa_router.get("/findings/{finding_id}", response_model=QAFindingResponse)
def get_finding(finding_id: UUID, db: Session = Depends(get_db)) -> dict:
    finding = db.get(QAFinding, finding_id)
    if finding is None:
        raise api_error(404, "QA_FINDING_NOT_FOUND", "QA finding was not found.", {"findingId": str(finding_id)})
    return {"finding": finding_payload(finding)}


@qa_router.patch("/findings/{finding_id}", response_model=QAFindingResponse)
def patch_finding(finding_id: UUID, payload: QAFindingPatchRequest, db: Session = Depends(get_db)) -> dict:
    finding = db.get(QAFinding, finding_id)
    if finding is None:
        raise api_error(404, "QA_FINDING_NOT_FOUND", "QA finding was not found.", {"findingId": str(finding_id)})
    if payload.status is not None:
        finding.status = payload.status
        if payload.status == QAFindingStatus.resolved:
            finding.resolved_at = utc_now()
    if payload.resolutionNotes is not None:
        finding.resolution_notes = payload.resolutionNotes
    db.commit()
    db.refresh(finding)
    return {"finding": finding_payload(finding)}


@qa_router.post("/audit", response_model=QAFindingListResponse)
def audit(db: Session = Depends(get_db)) -> dict:
    findings = run_audit(db)
    db.commit()
    return {"items": [finding_payload(finding) for finding in findings], "limit": len(findings), "offset": 0, "total": len(findings)}
