from sqlalchemy.orm import Session

from app.api.errors import api_error
from app.core.config import get_settings
from app.services.ask.answer_generator import generate_answer
from app.services.ask.ask_schemas import SUPPORTED_QUERY_TYPES, AskAnswer, AskRequest, ClassifiedQuestion, DirectAnswerMode
from app.services.ask.ask_trace_logger import fail_ask_run, finish_ask_run, log_context_limitations, log_validation_results, start_ask_run
from app.services.ask.citation_validator import validate_citations
from app.services.ask.evidence_context_builder import build_evidence_context
from app.services.ask.graph_augmented_retriever import retrieve_for_ask
from app.services.ask.insufficiency_detector import detect_insufficiency
from app.services.ask.metadata_filter_builder import build_filters
from app.services.ask.question_classifier import classify_question
from app.services.ask.uncertainty_builder import build_uncertainties
from app.services.personalization.personalization_filters import apply_watchlist_filter


def answer_question(db: Session, request: AskRequest) -> AskAnswer:
    settings = get_settings()
    if settings.is_staging_or_production and not settings.real_ask_enabled:
        raise api_error(
            403,
            "REAL_ASK_DISABLED",
            "Set REAL_ASK_ENABLED=true before using Ask in this environment.",
            {"requiredFlag": "REAL_ASK_ENABLED"},
        )
    classification = classify_question(request.question)
    run = start_ask_run(
        db,
        request.question,
        classification.queryType,
        {"classificationReason": classification.reason, "filters": request.filters.model_dump(mode="json")},
    )
    try:
        if not classification.supported or classification.queryType not in SUPPORTED_QUERY_TYPES:
            answer = _unsupported_answer(classification)
            finish_ask_run(db, run, answer)
            db.commit()
            return answer
        filters = build_filters(request.filters)
        filters = apply_watchlist_filter(db, filters, request.watchlistId or request.filters.watchlistId)
        retrieval = retrieve_for_ask(db, request.question, classification.queryType, filters)
        context = build_evidence_context(db, request.question, classification.queryType, retrieval)
        validations = validate_citations(db, context)
        direct_answer, insufficiency_reasons = detect_insufficiency(classification.queryType, context, validations)
        uncertainties = build_uncertainties(context, direct_answer, insufficiency_reasons)
        answer = generate_answer(context, direct_answer, validations, uncertainties)
        log_validation_results(db, run, validations)
        log_context_limitations(db, run, context)
        finish_ask_run(db, run, answer)
        db.commit()
        return answer
    except Exception as exc:
        fail_ask_run(db, run, str(exc))
        db.commit()
        raise


def _unsupported_answer(classification: ClassifiedQuestion) -> AskAnswer:
    mode = DirectAnswerMode.unsupported
    answer = (
        "Direct Answer\n"
        "This question is outside the supported Ask AI scope.\n\n"
        "Evidence Supported Claims\n"
        "No evidence retrieval was performed for this unsupported question type.\n\n"
        "Contradicting or Limiting Evidence\n"
        f"{classification.reason}\n\n"
        "Evidence Gaps / Uncertainty\n"
        "Ask AI only answers from retrieved structured graph/evidence context.\n\n"
        "Confidence / Signal Note\n"
        "Confidence: 0.0 (very_low) - Unsupported question type.\n"
        "Signal: 0.0 (very_low) - Unsupported question type.\n\n"
        "Sources\n"
        "No valid supporting source citation is available."
    )
    return AskAnswer(
        answer=answer,
        directAnswer=mode,
        confidenceScore=0,
        confidenceBand="very_low",
        signalScore=0,
        signalBand="very_low",
        claims=[],
        supportingEvidence=[],
        contradictingEvidence=[],
        evidenceGaps=[],
        sourceLimitations=[classification.reason],
        uncertainties=["Unsupported question type."],
        citations=[],
        graphTraceId=None,
        retrievalTraceId=None,
    )
