from datetime import datetime
from decimal import Decimal

from sqlalchemy.orm import Session

from app.models import AskRun, AskRunEvidence
from app.services.ask.ask_schemas import AskAnswer, AskQueryType, EvidenceUsageType
from app.services.ask.citation_validator import CitationValidation


def start_ask_run(db: Session, question: str, query_type: AskQueryType, metadata: dict | None = None) -> AskRun:
    run = AskRun(question=question, query_type=query_type.value, status="running", started_at=datetime.utcnow(), ask_metadata=metadata or {})
    db.add(run)
    db.flush()
    return run


def finish_ask_run(db: Session, run: AskRun, answer: AskAnswer, *, status: str = "succeeded", error_message: str | None = None) -> AskRun:
    run.status = status
    run.finished_at = datetime.utcnow()
    run.direct_answer_mode = answer.directAnswer.value
    run.confidence_score = Decimal(str(answer.confidenceScore))
    run.signal_score = Decimal(str(answer.signalScore))
    run.graph_trace_id = answer.graphTraceId
    run.retrieval_trace_id = answer.retrievalTraceId
    run.error_message = error_message
    db.flush()
    return run


def fail_ask_run(db: Session, run: AskRun, error_message: str) -> AskRun:
    run.status = "failed"
    run.finished_at = datetime.utcnow()
    run.error_message = error_message
    db.flush()
    return run


def log_validation_results(db: Session, run: AskRun, validations: list[CitationValidation]) -> None:
    for validation in validations:
        db.add(
            AskRunEvidence(
                ask_run_id=run.id,
                evidence_id=validation.evidence.id,
                claim_id=validation.evidence.claim_id,
                source_id=validation.evidence.source_id,
                usage_type=validation.usage_type,
                citation_valid=validation.valid,
                validation_notes="; ".join(validation.notes),
            )
        )
    db.flush()


def log_context_limitations(db: Session, run: AskRun, context: dict) -> None:
    for gap in context.get("evidenceGaps", []):
        db.add(
            AskRunEvidence(
                ask_run_id=run.id,
                claim_id=gap.get("claimId"),
                usage_type=EvidenceUsageType.evidence_gap.value,
                citation_valid=False,
                validation_notes=gap.get("description"),
            )
        )
    for note in context.get("limitations", []):
        if "source" in note.lower() or "independent" in note.lower() or "policy" in note.lower():
            db.add(
                AskRunEvidence(
                    ask_run_id=run.id,
                    usage_type=EvidenceUsageType.source_limitation.value,
                    citation_valid=False,
                    validation_notes=note,
                )
            )
    db.flush()


def ask_run_item(run: AskRun) -> dict:
    return {
        "id": run.id,
        "question": run.question,
        "queryType": run.query_type,
        "status": run.status,
        "startedAt": run.started_at,
        "finishedAt": run.finished_at,
        "directAnswerMode": run.direct_answer_mode,
        "confidenceScore": float(run.confidence_score),
        "signalScore": float(run.signal_score),
        "graphTraceId": run.graph_trace_id,
        "retrievalTraceId": run.retrieval_trace_id,
        "errorMessage": run.error_message,
        "metadata": run.ask_metadata,
        "createdAt": run.created_at,
    }


def ask_run_evidence_item(item: AskRunEvidence) -> dict:
    return {
        "id": item.id,
        "askRunId": item.ask_run_id,
        "evidenceId": item.evidence_id,
        "claimId": item.claim_id,
        "sourceId": item.source_id,
        "usageType": item.usage_type,
        "citationValid": item.citation_valid,
        "validationNotes": item.validation_notes,
        "createdAt": item.created_at,
    }
