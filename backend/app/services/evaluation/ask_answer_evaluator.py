from decimal import Decimal

from sqlalchemy.orm import Session

from app.models import (
    AskRun,
    EvaluationEvaluatorType,
    EvaluationResult,
    EvaluationSample,
    EvaluationSampleStatus,
    EvidenceGap,
    QAFindingCategory,
    QAFindingSeverity,
)
from app.services.evaluation.source_policy_evaluator import create_qa_finding


def evaluate_ask_answer(db: Session, sample: EvaluationSample) -> list[EvaluationResult]:
    ask_run = db.get(AskRun, sample.ask_run_id or sample.target_id)
    if ask_run is None:
        return [_result(sample, "hallucination_rate", 1, False, "Ask run does not exist.")]

    valid_links = [link for link in ask_run.evidence_links if link.citation_valid]
    supporting_links = [link for link in valid_links if link.usage_type == "supporting"]
    gap_links = [link for link in ask_run.evidence_links if link.usage_type == "evidence_gap"]
    source_limitations = [link for link in ask_run.evidence_links if link.usage_type == "source_limitation"]
    failures: list[str] = []

    if ask_run.direct_answer_mode in {"supported", "mixed"} and not supporting_links:
        failures.append("Ask answer claims support but has no valid supporting evidence link.")
    if ask_run.direct_answer_mode == "insufficient_evidence" and supporting_links:
        failures.append("Ask answer says insufficient evidence despite valid supporting citation.")
    if ask_run.direct_answer_mode == "supported" and (gap_links or source_limitations):
        failures.append("Ask answer says supported while evidence gaps/source limitations were logged.")
    if float(ask_run.signal_score or 0) >= 65 and float(ask_run.confidence_score or 0) < 45 and ask_run.direct_answer_mode == "supported":
        failures.append("High signal / low confidence Ask run was overstated as supported.")

    metadata = ask_run.ask_metadata or {}
    if ask_run.direct_answer_mode == "supported" and metadata.get("unsupportedFallback"):
        failures.append("Unsupported/raw fallback metadata appeared on a supported answer.")

    if failures:
        create_qa_finding(
            db,
            QAFindingSeverity.critical,
            QAFindingCategory.ask_hallucination,
            "Ask answer not grounded in retrieved evidence",
            "; ".join(failures),
            affected_object_type="ask_run",
            affected_object_id=ask_run.id,
        )

    claim_ids = {link.claim_id for link in ask_run.evidence_links if link.claim_id}
    open_gaps = db.query(EvidenceGap).filter(EvidenceGap.claim_id.in_(claim_ids), EvidenceGap.status == "open").count() if claim_ids else 0
    gap_visible = bool(gap_links) or open_gaps == 0
    passed = not failures and gap_visible

    return [
        _result(
            sample,
            "hallucination_rate",
            0 if passed else 1,
            passed,
            "; ".join(failures) or "Ask run is grounded in retrieved evidence usage.",
        ),
        _result(
            sample,
            "evidence_gap_visibility_rate",
            1 if gap_visible else 0,
            gap_visible,
            "Open EvidenceGaps must be represented in Ask evidence usage logs.",
        ),
        _result(sample, "unsupported_answer_rate", 0 if passed else 1, passed, "Unsupported Ask answer behavior was evaluated."),
    ]


def _result(sample, metric, score, passed, notes):
    return EvaluationResult(
        sample_id=sample.id,
        metric_name=metric,
        score=Decimal(str(score)),
        passed=passed,
        evaluator_type=EvaluationEvaluatorType.automated,
        notes=notes,
    )


def persist_results(db: Session, sample: EvaluationSample, results: list[EvaluationResult]) -> list[EvaluationResult]:
    for result in results:
        db.add(result)
    sample.status = EvaluationSampleStatus.passed if all(result.passed for result in results) else EvaluationSampleStatus.failed
    db.flush()
    return results
