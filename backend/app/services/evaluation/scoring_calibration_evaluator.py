from decimal import Decimal

from sqlalchemy.orm import Session

from app.models import (
    Claim,
    EvaluationEvaluatorType,
    EvaluationResult,
    EvaluationSample,
    EvaluationSampleStatus,
    EvidenceGap,
    QAFindingCategory,
    QAFindingSeverity,
    ScoreExplanation,
    SourceType,
    SupportType,
)
from app.services.evaluation.source_policy_evaluator import create_qa_finding

COMMUNITY_SOURCE_TYPES = {SourceType.forum, SourceType.social}


def evaluate_scoring_calibration(db: Session, sample: EvaluationSample) -> list[EvaluationResult]:
    claim = db.get(Claim, sample.claim_id or sample.target_id)
    if claim is None:
        return [_result(sample, "confidence_calibration", 0, False, "Claim record does not exist.")]

    evidence_items = list(claim.evidence_items)
    open_blocking_gaps = (
        db.query(EvidenceGap)
        .filter(EvidenceGap.claim_id == claim.id, EvidenceGap.status == "open", EvidenceGap.severity == "blocking")
        .all()
    )
    explanation = (
        db.query(ScoreExplanation)
        .filter(ScoreExplanation.target_type == "claim", ScoreExplanation.target_id == claim.id)
        .order_by(ScoreExplanation.created_at.desc())
        .first()
    )
    confidence = float(claim.confidence_score or 0)
    event_signal = float(claim.event.signal_score or 0) if claim.event else 0
    failures: list[str] = []

    community_only = bool(evidence_items) and all(
        item.source and item.source.source_type in COMMUNITY_SOURCE_TYPES for item in evidence_items
    )
    if community_only and confidence >= 65:
        failures.append("Community-only claim has high confidence.")
    if open_blocking_gaps and confidence > 45:
        failures.append("Open blocking EvidenceGap did not cap confidence.")
    if (
        evidence_items
        and all(item.support_type in {SupportType.mentions, SupportType.context} for item in evidence_items)
        and confidence > 45
    ):
        failures.append("Mentions/context evidence appears to raise confidence.")
    if (
        any(item.support_type == SupportType.secondary_report for item in evidence_items)
        and not any(item.support_type == SupportType.primary_evidence for item in evidence_items)
        and confidence > 65
    ):
        failures.append("Secondary-report-only claim exceeds confidence cap.")
    if event_signal >= 65 and confidence < 45 and claim.status == "confirmed":
        failures.append("High signal / low confidence claim was marked confirmed.")
    if explanation and float(explanation.signal_score or 0) == float(explanation.confidence_score or 0) and event_signal:
        failures.append("ScoreExplanation appears to merge confidence and signal.")

    passed = not failures
    if not passed:
        create_qa_finding(
            db,
            QAFindingSeverity.high,
            QAFindingCategory.confidence_signal_mix,
            "Scoring calibration violation",
            "; ".join(failures),
            affected_object_type="claim",
            affected_object_id=claim.id,
        )
    return [
        _result(
            sample,
            "confidence_calibration",
            1 if passed else 0,
            passed,
            "; ".join(failures) or "Confidence respects evidence type, gaps, and source policy.",
        ),
        _result(sample, "signal_confidence_separation", 1 if passed else 0, passed, "Signal and confidence separation checked."),
        _result(
            sample,
            "high_signal_low_confidence_correctness",
            1 if not (event_signal >= 65 and confidence < 45 and claim.status == "confirmed") else 0,
            passed,
            "High-signal/low-confidence status checked.",
        ),
        _result(
            sample,
            "evidence_gap_penalty_correctness",
            1 if not (open_blocking_gaps and confidence > 45) else 0,
            not (open_blocking_gaps and confidence > 45),
            "EvidenceGap cap checked.",
        ),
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
