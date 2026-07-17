from datetime import datetime

from sqlalchemy.orm import Session

from app.models import EvaluationResult, EvaluationRun, EvaluationSample, EvaluationSampleStatus, EvaluationSampleType, PipelineRunStatus
from app.services.evaluation.ask_answer_evaluator import evaluate_ask_answer
from app.services.evaluation.citation_evaluator import evaluate_citations
from app.services.evaluation.claim_support_evaluator import evaluate_claim_support, evaluate_evidence_support
from app.services.evaluation.evaluation_sampler import EvaluationSampler
from app.services.evaluation.graph_retrieval_evaluator import evaluate_graph_retrieval
from app.services.evaluation.qa_audit_runner import run_qa_audit
from app.services.evaluation.scoring_calibration_evaluator import evaluate_scoring_calibration
from app.services.evaluation.source_policy_evaluator import evaluate_source_policy


def run_evaluation(db: Session, *, run_type: str = "full", sample_limit: int = 20) -> EvaluationRun:
    run = EvaluationRun(run_type=run_type, status=PipelineRunStatus.running, started_at=datetime.utcnow(), run_metadata={"step": "step10_evaluation"})
    db.add(run)
    db.flush()
    try:
        samples, explanation = EvaluationSampler(db).generate(limit=sample_limit)
        run.samples_created = len(samples)
        results: list[EvaluationResult] = []
        for sample in samples:
            sample_results = evaluate_sample(db, sample)
            results.extend(sample_results)
        run.samples_evaluated = len(samples)
        run.pass_count = sum(1 for result in results if result.passed)
        run.fail_count = sum(1 for result in results if not result.passed)
        run.status = PipelineRunStatus.succeeded if run.fail_count == 0 else PipelineRunStatus.partial
        run.finished_at = datetime.utcnow()
        run.run_metadata = {**(run.run_metadata or {}), "samplingExplanation": explanation}
        db.flush()
    except Exception as exc:
        run.status = PipelineRunStatus.failed
        run.finished_at = datetime.utcnow()
        run.error_message = str(exc)
        db.flush()
        raise
    return run


def evaluate_sample(db: Session, sample: EvaluationSample) -> list[EvaluationResult]:
    if sample.sample_type == EvaluationSampleType.ask_answer:
        results = evaluate_ask_answer(db, sample)
    elif sample.sample_type == EvaluationSampleType.citation_correctness:
        results = evaluate_citations(db, sample)
    elif sample.sample_type == EvaluationSampleType.graph_retrieval:
        results = evaluate_graph_retrieval(db, sample)
    elif sample.sample_type in {EvaluationSampleType.confidence_scoring, EvaluationSampleType.signal_scoring}:
        results = evaluate_scoring_calibration(db, sample)
    elif sample.sample_type == EvaluationSampleType.source_policy:
        results = evaluate_source_policy(db, sample)
    elif sample.evidence_id:
        results = evaluate_evidence_support(db, sample)
    else:
        results = evaluate_claim_support(db, sample)

    for result in results:
        db.add(result)
    sample.status = EvaluationSampleStatus.passed if all(result.passed for result in results) else EvaluationSampleStatus.failed
    db.flush()
    return results


def run_manual_review(db: Session, sample: EvaluationSample, *, metric_name: str, score: float, passed: bool, notes: str | None, metadata: dict | None) -> EvaluationResult:
    result = EvaluationResult(
        sample_id=sample.id,
        metric_name=metric_name,
        score=score,
        passed=passed,
        evaluator_type="manual",
        notes=notes,
        result_metadata=metadata,
    )
    db.add(result)
    sample.status = EvaluationSampleStatus.reviewed
    sample.reviewed_at = datetime.utcnow()
    db.flush()
    return result


def run_audit(db: Session) -> list:
    return run_qa_audit(db)

