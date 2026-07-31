from decimal import Decimal

from sqlalchemy.orm import Session

from app.models import (
    Claim,
    EvaluationEvaluatorType,
    EvaluationResult,
    EvaluationSample,
    EvaluationSampleStatus,
    Evidence,
    QAFindingCategory,
    QAFindingSeverity,
    SourceType,
    SupportType,
)
from app.services.evaluation.source_policy_evaluator import create_qa_finding

COMMUNITY_SOURCE_TYPES = {SourceType.forum, SourceType.social}
SUPPORT_TYPES = {SupportType.supports, SupportType.primary_evidence}
NON_SUPPORT_TYPES = {SupportType.mentions, SupportType.context}


def evaluate_claim_support(db: Session, sample: EvaluationSample) -> list[EvaluationResult]:
    claim = db.get(Claim, sample.claim_id or sample.target_id)
    if claim is None:
        return [_result(sample, "claim_support_accuracy", 0, False, "Claim record does not exist.")]
    return _evaluate_claim(db, sample, claim)


def _evaluate_claim(db: Session, sample: EvaluationSample, claim: Claim) -> list[EvaluationResult]:
    evidence_items = list(claim.evidence_items)
    notes: list[str] = []
    passed = True
    evaluator_type = EvaluationEvaluatorType.automated

    if not evidence_items:
        if claim.status in {"confirmed", "supported"}:
            passed = False
            notes.append("Supported/confirmed claim has no evidence records.")
        else:
            evaluator_type = EvaluationEvaluatorType.hybrid
            notes.append("No evidence attached; manual review should verify unverified status.")

    support_items = [item for item in evidence_items if item.support_type in SUPPORT_TYPES]
    contradiction_items = [item for item in evidence_items if item.support_type == SupportType.contradicts]
    weak_items = [item for item in evidence_items if item.support_type in NON_SUPPORT_TYPES]

    if weak_items and claim.status in {"confirmed", "supported"} and not support_items:
        passed = False
        notes.append("Mentions/context evidence is being treated as support.")
        create_qa_finding(
            db,
            QAFindingSeverity.critical,
            QAFindingCategory.unsupported_claim,
            "Claim supported only by mentions/context evidence",
            "Mentions and context may be shown as retrieved evidence but cannot confirm a factual claim.",
            affected_object_type="claim",
            affected_object_id=claim.id,
        )

    if contradiction_items and claim.status == "confirmed":
        passed = False
        notes.append("Confirmed claim has contradiction evidence without dispute status.")

    for item in evidence_items:
        if not item.source:
            passed = False
            notes.append(f"Evidence {item.id} has no source relationship.")
        if not item.evidence_text:
            evaluator_type = EvaluationEvaluatorType.hybrid
            notes.append(f"Evidence {item.id} has no text span; semantic review required.")
        if (
            item.source
            and item.source.source_type in COMMUNITY_SOURCE_TYPES
            and item.support_type in SUPPORT_TYPES
            and claim.claim_type != "community_signal"
        ):
            passed = False
            notes.append("Community/forum/social source is used as factual support.")
            create_qa_finding(
                db,
                QAFindingSeverity.critical,
                QAFindingCategory.community_signal_as_fact,
                "Community source used as factual confirmation",
                "Community, forum, and social sources may generate signal but must not directly confirm facts.",
                affected_object_type="claim",
                affected_object_id=claim.id,
            )

    return [
        _result(
            sample,
            "claim_support_accuracy",
            1 if passed else 0,
            passed,
            "; ".join(notes) or "Claim support records follow Step 10 evidence rules.",
            evaluator_type,
        ),
        _result(
            sample,
            "mentions_as_support_rate",
            0 if passed else 1,
            passed,
            "Mentions/context are checked separately from support.",
            evaluator_type,
        ),
        _result(sample, "support_type_accuracy", 1 if passed else 0, passed, "Support type semantics were evaluated.", evaluator_type),
    ]


def evaluate_evidence_support(db: Session, sample: EvaluationSample) -> list[EvaluationResult]:
    evidence = db.get(Evidence, sample.evidence_id or sample.target_id)
    if evidence is None:
        return [_result(sample, "support_type_accuracy", 0, False, "Evidence record does not exist.")]
    if evidence.claim is None:
        return [_result(sample, "claim_support_accuracy", 0, False, "Evidence is not linked to a claim.")]
    return _evaluate_claim(db, sample, evidence.claim)


def _result(
    sample: EvaluationSample, metric: str, score: float, passed: bool, notes: str, evaluator_type=EvaluationEvaluatorType.automated
) -> EvaluationResult:
    return EvaluationResult(
        sample_id=sample.id, metric_name=metric, score=Decimal(str(score)), passed=passed, evaluator_type=evaluator_type, notes=notes
    )


def persist_results(db: Session, sample: EvaluationSample, results: list[EvaluationResult]) -> list[EvaluationResult]:
    for result in results:
        db.add(result)
    sample.status = EvaluationSampleStatus.passed if all(result.passed for result in results) else EvaluationSampleStatus.failed
    db.flush()
    return results
