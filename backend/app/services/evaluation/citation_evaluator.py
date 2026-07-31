from decimal import Decimal

from sqlalchemy.orm import Session

from app.models import (
    AskRun,
    EvaluationEvaluatorType,
    EvaluationResult,
    EvaluationSample,
    EvaluationSampleStatus,
    Evidence,
    GraphRetrievalTrace,
    QAFindingCategory,
    QAFindingSeverity,
    SupportType,
)
from app.services.evaluation.source_policy_evaluator import create_qa_finding

VALID_SUPPORT_TYPES = {SupportType.supports, SupportType.primary_evidence, SupportType.contradicts}


def evaluate_citations(db: Session, sample: EvaluationSample) -> list[EvaluationResult]:
    ask_run = db.get(AskRun, sample.ask_run_id or sample.target_id)
    if ask_run is None:
        return [_result(sample, "citation_correctness", 0, False, "Ask run does not exist.")]

    links = list(ask_run.evidence_links)
    trace = (
        db.get(GraphRetrievalTrace, ask_run.retrieval_trace_id or ask_run.graph_trace_id)
        if (ask_run.retrieval_trace_id or ask_run.graph_trace_id)
        else None
    )
    trace_evidence_ids = set(trace.evidence_ids or []) if trace else set()
    failures: list[str] = []
    valid_count = 0

    for link in links:
        evidence = db.get(Evidence, link.evidence_id) if link.evidence_id else None
        if evidence is None and link.citation_valid:
            failures.append("Citation validation row points at missing evidence.")
        if evidence and str(evidence.id) not in trace_evidence_ids and link.citation_valid:
            failures.append(f"Citation {evidence.id} was not in retrieved graph path.")
        if evidence and evidence.support_type not in VALID_SUPPORT_TYPES and link.citation_valid:
            failures.append(f"Citation {evidence.id} uses {evidence.support_type.value}, which cannot support an answer claim.")
        if evidence and evidence.claim_id != link.claim_id:
            failures.append(f"Citation {evidence.id} does not belong to logged claim context.")
        if evidence and not evidence.url:
            failures.append(f"Citation {evidence.id} has no source URL.")
        if (
            link.citation_valid
            and evidence
            and evidence.support_type in VALID_SUPPORT_TYPES
            and (not trace or str(evidence.id) in trace_evidence_ids)
        ):
            valid_count += 1

    if ask_run.direct_answer_mode in {"supported", "mixed", "disputed"} and valid_count == 0:
        failures.append("Material Ask answer has no valid supporting citation.")

    passed = not failures
    if not passed:
        create_qa_finding(
            db,
            QAFindingSeverity.critical,
            QAFindingCategory.invalid_citation,
            "Invalid Ask citation",
            "; ".join(failures),
            affected_object_type="ask_run",
            affected_object_id=ask_run.id,
        )
    return [
        _result(
            sample,
            "citation_correctness",
            1 if passed else 0,
            passed,
            "; ".join(failures) or "Citations exist in retrieved graph paths and match evidence support semantics.",
        ),
        _result(sample, "citation_in_retrieved_path", 1 if passed else 0, passed, "Citation path membership checked."),
        _result(sample, "invalid_citation_rate", 0 if passed else 1, passed, "Invalid citation rate is binary per Ask run sample."),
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
