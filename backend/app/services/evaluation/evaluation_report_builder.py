from collections import defaultdict

from sqlalchemy.orm import Session

from app.models import EvaluationResult, EvaluationRun, EvaluationSample
from app.services.evaluation.evaluation_schemas import ALL_METRICS, MVP_THRESHOLDS


def sample_payload(sample: EvaluationSample) -> dict:
    return {
        "id": sample.id,
        "sampleType": sample.sample_type,
        "targetType": sample.target_type,
        "targetId": sample.target_id,
        "sourceId": sample.source_id,
        "eventId": sample.event_id,
        "claimId": sample.claim_id,
        "evidenceId": sample.evidence_id,
        "askRunId": sample.ask_run_id,
        "graphTraceId": sample.graph_trace_id,
        "status": sample.status,
        "assignedTo": sample.assigned_to,
        "createdAt": sample.created_at,
        "reviewedAt": sample.reviewed_at,
        "metadata": sample.sample_metadata,
    }


def result_payload(result: EvaluationResult) -> dict:
    return {
        "id": result.id,
        "sampleId": result.sample_id,
        "metricName": result.metric_name,
        "score": float(result.score),
        "passed": result.passed,
        "evaluatorType": result.evaluator_type,
        "notes": result.notes,
        "createdAt": result.created_at,
        "metadata": result.result_metadata,
    }


def run_payload(run: EvaluationRun) -> dict:
    return {
        "id": run.id,
        "runType": run.run_type,
        "status": run.status,
        "startedAt": run.started_at,
        "finishedAt": run.finished_at,
        "samplesCreated": run.samples_created,
        "samplesEvaluated": run.samples_evaluated,
        "passCount": run.pass_count,
        "failCount": run.fail_count,
        "errorMessage": run.error_message,
        "metadata": run.run_metadata,
    }


def finding_payload(finding) -> dict:
    return {
        "id": finding.id,
        "severity": finding.severity,
        "category": finding.category,
        "title": finding.title,
        "description": finding.description,
        "affectedFile": finding.affected_file,
        "affectedObjectType": finding.affected_object_type,
        "affectedObjectId": finding.affected_object_id,
        "status": finding.status,
        "createdAt": finding.created_at,
        "resolvedAt": finding.resolved_at,
        "resolutionNotes": finding.resolution_notes,
    }


def real_data_trial_payload(trial) -> dict:
    return {
        "id": trial.id,
        "status": trial.status,
        "startedAt": trial.started_at,
        "finishedAt": trial.finished_at,
        "sourceCount": trial.source_count,
        "rawItemsInserted": trial.raw_items_inserted,
        "duplicateRate": float(trial.duplicate_rate),
        "extractionSampleCount": trial.extraction_sample_count,
        "claimSupportAccuracy": float(trial.claim_support_accuracy),
        "citationCorrectness": float(trial.citation_correctness),
        "unsupportedInferenceRate": float(trial.unsupported_inference_rate),
        "communitySignalAsFactCount": trial.community_signal_as_fact_count,
        "fakeGraphPathCount": trial.fake_graph_path_count,
        "askAiUnsupportedAnswerCount": trial.ask_ai_unsupported_answer_count,
        "criticalFindingsCount": trial.critical_findings_count,
        "metadata": trial.trial_metadata,
        "createdAt": trial.created_at,
    }


def build_metrics(db: Session) -> list[dict]:
    rows = db.query(EvaluationResult).all()
    by_metric: dict[str, list[EvaluationResult]] = defaultdict(list)
    for row in rows:
        by_metric[row.metric_name].append(row)
    metrics = []
    for metric in ALL_METRICS:
        metric_rows = by_metric.get(metric, [])
        evaluated = len(metric_rows)
        passed = sum(1 for row in metric_rows if row.passed)
        average_score = sum(float(row.score) for row in metric_rows) / evaluated if evaluated else None
        metrics.append(
            {"metricName": metric, "evaluated": evaluated, "passed": passed, "failed": evaluated - passed, "averageScore": average_score}
        )
    return metrics


def build_metrics_summary(db: Session) -> dict:
    total_samples = db.query(EvaluationSample).count()
    total_results = db.query(EvaluationResult).count()
    failed_results = db.query(EvaluationResult).filter(EvaluationResult.passed.is_(False)).count()
    metrics = build_metrics(db)
    return {
        "totalSamples": total_samples,
        "totalResults": total_results,
        "failedResults": failed_results,
        "metricsWithResults": sum(1 for metric in metrics if metric["evaluated"]),
        "mvpThresholds": MVP_THRESHOLDS,
        "metrics": metrics,
    }
