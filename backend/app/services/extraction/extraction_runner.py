from uuid import UUID

from sqlalchemy.orm import Session, joinedload

from app.api.errors import api_error
from app.models import (
    ExtractionReviewItem,
    ExtractionReviewStatus,
    ExtractionReviewType,
    ExtractionRun,
    PipelineRunStatus,
    PipelineStepStatus,
    RawItem,
    RawItemReviewStatus,
    SourceType,
    SupportType,
)
from app.models.enums import EvidenceGapSeverity, EvidenceGapType
from app.services.data_origin_guard import ensure_real_raw_item_for_extraction
from app.services.extraction import (
    claim_extractor,
    contradiction_detector,
    entity_extractor,
    evidence_linker,
    evidence_span_extractor,
    support_classifier,
)
from app.services.extraction.extraction_audit_logger import finish_run, log_step, start_run
from app.services.extraction.extraction_schemas import ClaimCandidate, SourceContext
from app.services.extraction.extraction_validator import ExtractionValidationError
from app.services.extraction.llm_provider import LLMProvider, LLMProviderUnavailable, get_default_provider

RUNNABLE_RAW_ITEM_STATUSES = {
    RawItemReviewStatus.reviewed,
    RawItemReviewStatus.event_candidate_created,
    RawItemReviewStatus.attached_to_event,
}


def _raw_item_or_404(db: Session, raw_item_id: UUID) -> RawItem:
    raw_item = (
        db.query(RawItem).options(joinedload(RawItem.source), joinedload(RawItem.event_items)).filter(RawItem.id == raw_item_id).first()
    )
    if raw_item is None:
        raise api_error(404, "RAW_ITEM_NOT_FOUND", "Raw item was not found.", {"rawItemId": str(raw_item_id)})
    return raw_item


def _event_id_for_raw_item(raw_item: RawItem) -> str | None:
    if not raw_item.event_items:
        return None
    return str(raw_item.event_items[0].event_id)


def _source_context_for_raw_item(raw_item: RawItem) -> SourceContext:
    registry = getattr(raw_item.source, "registry", None)
    return SourceContext(
        rawItemId=str(raw_item.id),
        sourceId=str(raw_item.source_id),
        sourceName=raw_item.source.name if raw_item.source else None,
        sourceType=raw_item.source_type.value,
        canConfirmFacts=bool(getattr(registry, "can_confirm_facts", False)),
        canGenerateSignals=bool(getattr(registry, "can_generate_signals", False)),
        requiresCorroboration=bool(getattr(registry, "requires_corroboration", True)),
        confirmationScope=getattr(registry, "confirmation_scope", None),
        maxClaimStatusAllowed=getattr(getattr(registry, "max_claim_status_allowed", None), "value", None),
        eventId=_event_id_for_raw_item(raw_item),
    )


def _review_item(
    run: ExtractionRun,
    raw_item: RawItem,
    review_type: ExtractionReviewType,
    payload: dict,
    validation_errors: list | None = None,
) -> ExtractionReviewItem:
    return ExtractionReviewItem(
        run_id=run.id,
        raw_item_id=raw_item.id,
        review_type=review_type,
        status=ExtractionReviewStatus.pending,
        payload=payload,
        validation_errors=validation_errors,
    )


def _gap_payload(
    raw_item: RawItem, claim: ClaimCandidate, gap_type: EvidenceGapType, description: str, severity: EvidenceGapSeverity
) -> dict:
    return {
        "claimText": claim.text,
        "claimType": claim.claimType.value,
        "rawItemId": str(raw_item.id),
        "sourceId": str(raw_item.source_id),
        "gapType": gap_type.value,
        "description": description,
        "severity": severity.value,
    }


def _gap_candidates(raw_item: RawItem, claim: ClaimCandidate, support_type: SupportType | None) -> list[dict]:
    gaps: list[dict] = []
    if raw_item.source_type in {SourceType.forum, SourceType.social}:
        gaps.append(
            _gap_payload(
                raw_item,
                claim,
                EvidenceGapType.only_community_signal,
                "Community/social extraction can create signal candidates but needs non-community evidence before factual use.",
                EvidenceGapSeverity.blocking,
            )
        )
        gaps.append(
            _gap_payload(
                raw_item,
                claim,
                EvidenceGapType.missing_official_confirmation,
                "Community signal is missing official or primary confirmation.",
                EvidenceGapSeverity.blocking,
            )
        )
    if raw_item.source_type == SourceType.news or support_type == SupportType.secondary_report:
        gaps.append(
            _gap_payload(
                raw_item,
                claim,
                EvidenceGapType.only_secondary_reports,
                "Secondary report requires corroboration before stronger claim status.",
                EvidenceGapSeverity.high,
            )
        )
        gaps.append(
            _gap_payload(
                raw_item,
                claim,
                EvidenceGapType.missing_primary_source,
                "Primary evidence is missing for this extracted claim.",
                EvidenceGapSeverity.high,
            )
        )
    if not claim.evidenceSpan:
        gaps.append(
            _gap_payload(
                raw_item,
                claim,
                EvidenceGapType.insufficient_direct_evidence,
                "Inference candidate has assumptions but no direct evidence span.",
                EvidenceGapSeverity.high,
            )
        )
    if str(claim.domain or "").lower() in {"benchmark", "technical_benchmark"} and raw_item.source_type not in {
        SourceType.academic,
        SourceType.database,
        SourceType.github,
    }:
        gaps.append(
            _gap_payload(
                raw_item,
                claim,
                EvidenceGapType.missing_technical_benchmark,
                "Benchmark claim needs benchmark, paper, repository, or database support.",
                EvidenceGapSeverity.high,
            )
        )
    gaps.append(
        _gap_payload(
            raw_item,
            claim,
            EvidenceGapType.missing_source_independence,
            "Only this RawItem source is linked at extraction time; independence must be reviewed.",
            EvidenceGapSeverity.medium,
        )
    )
    gaps.append(
        _gap_payload(
            raw_item,
            claim,
            EvidenceGapType.missing_contradiction_check,
            "Claim still needs contradiction review against other same-event or same-topic evidence.",
            EvidenceGapSeverity.medium,
        )
    )
    return gaps


def run_extraction_for_raw_item(db: Session, raw_item_id: UUID, provider: LLMProvider | None = None) -> ExtractionRun:
    raw_item = _raw_item_or_404(db, raw_item_id)
    ensure_real_raw_item_for_extraction(raw_item)
    if raw_item.review_status not in RUNNABLE_RAW_ITEM_STATUSES:
        raise api_error(
            409,
            "RAW_ITEM_NOT_REVIEWED",
            "Extraction can run only on reviewed or event-associated RawItems.",
            {"rawItemId": str(raw_item_id), "reviewStatus": raw_item.review_status.value},
        )

    llm = provider or get_default_provider()
    run = ExtractionRun(
        raw_item_id=raw_item.id,
        status=PipelineRunStatus.queued,
        provider_name=getattr(llm, "provider_name", "unknown"),
        model_name=getattr(llm, "model_name", None),
        input_count=1,
        extraction_metadata={
            "sourceType": raw_item.source_type.value,
            "eventId": _event_id_for_raw_item(raw_item),
            "dataOrigin": raw_item.data_origin.value,
        },
    )
    db.add(run)
    db.flush()
    start_run(run)
    source_context = _source_context_for_raw_item(raw_item)
    run.extraction_metadata = (run.extraction_metadata or {}) | {"sourceContext": source_context.model_dump()}

    try:
        entities = entity_extractor.extract_entities(raw_item, llm, source_context)
        for entity in entities.entities:
            db.add(
                _review_item(
                    run,
                    raw_item,
                    ExtractionReviewType.entity,
                    {
                        "name": entity.name,
                        "entityType": entity.entityType,
                        "aliases": entity.aliases,
                        "role": entity.role,
                        "evidenceSpan": entity.evidenceSpan,
                        "confidence": entity.confidence,
                        "eventId": _event_id_for_raw_item(raw_item),
                    },
                )
            )
        log_step(
            db, run, step_name="extract_entities", status=PipelineStepStatus.succeeded, input_count=1, output_count=len(entities.entities)
        )

        claims = claim_extractor.extract_claims(raw_item, llm, source_context, entities)
        for claim in claims.claims:
            db.add(
                _review_item(
                    run,
                    raw_item,
                    ExtractionReviewType.claim,
                    {
                        "text": claim.text,
                        "claimType": claim.claimType.value,
                        "status": claim.status.value,
                        "evidenceSpan": claim.evidenceSpan,
                        "entities": claim.entities,
                        "assumptions": claim.assumptions,
                        "sourceGrounded": claim.sourceGrounded,
                        "confidence": claim.confidence,
                        "uncertainty": claim.uncertainty,
                        "domain": claim.domain,
                        "subject": claim.subject,
                        "entityNames": claim.entityNames,
                        "eventId": _event_id_for_raw_item(raw_item),
                    },
                )
            )
        log_step(db, run, step_name="extract_claims", status=PipelineStepStatus.succeeded, input_count=1, output_count=len(claims.claims))

        spans = evidence_span_extractor.extract_evidence_spans(raw_item, llm, claims)
        span_by_claim = {span.claimText: span.evidenceSpan for span in spans.spans}
        log_step(
            db,
            run,
            step_name="extract_evidence_spans",
            status=PipelineStepStatus.succeeded,
            input_count=len(claims.claims),
            output_count=len(spans.spans),
        )

        evidence_link_count = 0
        evidence_items: list[dict] = []
        for claim in claims.claims:
            span = span_by_claim.get(claim.text) or claim.evidenceSpan
            if not span:
                for gap in _gap_candidates(raw_item, claim, None):
                    db.add(_review_item(run, raw_item, ExtractionReviewType.evidence_gap, gap))
                continue
            try:
                classification = support_classifier.classify_support(raw_item, llm, claim, span, source_context)
                payload = evidence_linker.review_payload_for_evidence_link(raw_item, claim, classification)
                db.add(_review_item(run, raw_item, ExtractionReviewType.evidence_link, payload))
                evidence_items.append(payload)
                evidence_link_count += 1
                for gap in _gap_candidates(raw_item, claim, classification.supportType):
                    db.add(_review_item(run, raw_item, ExtractionReviewType.evidence_gap, gap))
            except ExtractionValidationError as exc:
                for gap in _gap_candidates(raw_item, claim, None):
                    db.add(_review_item(run, raw_item, ExtractionReviewType.evidence_gap, gap))
                log_step(
                    db,
                    run,
                    step_name="classify_evidence_support",
                    status=PipelineStepStatus.failed,
                    input_count=1,
                    error_count=1,
                    message=str(exc),
                    details={"code": exc.code, **exc.details},
                )
        log_step(
            db,
            run,
            step_name="link_evidence",
            status=PipelineStepStatus.succeeded,
            input_count=len(claims.claims),
            output_count=evidence_link_count,
        )

        contradictions = contradiction_detector.detect_contradictions(
            raw_item,
            llm,
            claims,
            evidence_items,
            event_context={"eventId": _event_id_for_raw_item(raw_item)},
        )
        for contradiction in contradictions.contradictions:
            db.add(
                _review_item(
                    run,
                    raw_item,
                    ExtractionReviewType.contradiction,
                    contradiction_detector.contradiction_review_payload(
                        raw_item,
                        contradiction.claimA,
                        contradiction.evidenceA,
                        contradiction.explanation,
                    )
                    | {
                        "claimA": contradiction.claimA,
                        "claimB": contradiction.claimB,
                        "evidenceA": contradiction.evidenceA,
                        "evidenceB": contradiction.evidenceB,
                        "contradictionType": contradiction.contradictionType,
                        "confidence": contradiction.confidence,
                    },
                )
            )
        log_step(
            db,
            run,
            step_name="detect_contradictions",
            status=PipelineStepStatus.succeeded,
            input_count=len(claims.claims),
            output_count=len(contradictions.contradictions),
        )
        rejected_items = (
            db.query(ExtractionReviewItem)
            .filter(
                ExtractionReviewItem.run_id == run.id,
                ExtractionReviewItem.status == ExtractionReviewStatus.rejected,
            )
            .count()
        )
        run.extraction_metadata = (run.extraction_metadata or {}) | {
            "entities_extracted": len(entities.entities),
            "claims_extracted": len(claims.claims),
            "evidence_items_extracted": evidence_link_count,
            "contradictions_detected": len(contradictions.contradictions),
            "rejected_items": rejected_items,
        }
        finish_run(run)
    except (ExtractionValidationError, LLMProviderUnavailable) as exc:
        run.status = PipelineRunStatus.failed
        run.error_message = str(exc)
        log_step(
            db,
            run,
            step_name="extraction_validation",
            status=PipelineStepStatus.failed,
            input_count=1,
            error_count=1,
            message=str(exc),
            details=getattr(exc, "details", {}),
        )

    db.commit()
    db.refresh(run)
    return run


def extraction_status_for_raw_item(db: Session, raw_item_id: UUID) -> dict:
    raw_item = _raw_item_or_404(db, raw_item_id)
    latest = db.query(ExtractionRun).filter(ExtractionRun.raw_item_id == raw_item.id).order_by(ExtractionRun.created_at.desc()).first()
    pending = (
        db.query(ExtractionReviewItem)
        .filter(
            ExtractionReviewItem.raw_item_id == raw_item.id,
            ExtractionReviewItem.status == ExtractionReviewStatus.pending,
        )
        .count()
    )
    return {
        "rawItemId": raw_item.id,
        "latestRunId": latest.id if latest else None,
        "latestStatus": latest.status if latest else None,
        "pendingReviewCount": pending,
    }


def extracted_claims_for_raw_item(db: Session, raw_item_id: UUID) -> dict:
    _raw_item_or_404(db, raw_item_id)
    items = (
        db.query(ExtractionReviewItem)
        .filter(
            ExtractionReviewItem.raw_item_id == raw_item_id,
            ExtractionReviewItem.review_type == ExtractionReviewType.claim,
        )
        .order_by(ExtractionReviewItem.created_at.asc())
        .all()
    )
    return {"rawItemId": raw_item_id, "items": items}
