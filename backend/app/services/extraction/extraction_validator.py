from pydantic import ValidationError

from app.models import ClaimType, RawItem, SourceType, SupportType
from app.services.extraction.extraction_schemas import (
    ClaimCandidate,
    ClaimExtractionResult,
    ContradictionDetectionResult,
    EntityExtractionResult,
    EvidenceClassificationResult,
    EvidenceSpanExtractionResult,
)

MAX_EVIDENCE_SPAN_CHARS = 500
COMMUNITY_SOURCE_TYPES = {SourceType.forum, SourceType.social}


class ExtractionValidationError(ValueError):
    def __init__(self, code: str, message: str, details: dict | None = None):
        super().__init__(message)
        self.code = code
        self.details = details or {}


def raw_item_text(raw_item: RawItem) -> str:
    return "\n".join(part for part in [raw_item.title, raw_item.snippet, raw_item.raw_text] if part)


def validate_model(model_cls, value):
    if isinstance(value, model_cls):
        return value
    try:
        return model_cls.model_validate(value)
    except ValidationError as exc:
        raise ExtractionValidationError(
            "INVALID_LLM_SCHEMA", "LLM output failed strict extraction schema validation.", {"errors": exc.errors()}
        ) from exc


def span_exists(raw_item: RawItem, span: str | None) -> bool:
    if not span:
        return False
    return span.lower() in raw_item_text(raw_item).lower()


def validate_evidence_span(raw_item: RawItem, span: str | None, *, field_name: str = "evidenceSpan") -> None:
    if not span:
        raise ExtractionValidationError(
            "EVIDENCE_SPAN_REQUIRED", "Extraction candidate is missing a required evidence span.", {"field": field_name}
        )
    if len(span) > MAX_EVIDENCE_SPAN_CHARS:
        raise ExtractionValidationError(
            "EVIDENCE_SPAN_TOO_LONG", "Evidence span is too long for reviewable evidence.", {"maxChars": MAX_EVIDENCE_SPAN_CHARS}
        )
    if not span_exists(raw_item, span):
        raise ExtractionValidationError(
            "EVIDENCE_SPAN_NOT_FOUND", "Evidence span must appear in the RawItem title, snippet, or text.", {"span": span}
        )


def validate_entity_result(raw_item: RawItem, value) -> EntityExtractionResult:
    result = validate_model(EntityExtractionResult, value)
    for entity in result.entities:
        validate_evidence_span(raw_item, entity.evidenceSpan)
    return result


def validate_claim_candidate(raw_item: RawItem, claim: ClaimCandidate) -> None:
    if claim.evidenceSpan:
        validate_evidence_span(raw_item, claim.evidenceSpan)
    elif claim.claimType != ClaimType.inference or not claim.assumptions:
        raise ExtractionValidationError(
            "CLAIM_EVIDENCE_SPAN_REQUIRED",
            "Claim extraction requires an evidence span unless it is explicitly marked as an inference with assumptions.",
            {"claimText": claim.text},
        )
    if not claim.sourceGrounded and claim.claimType != ClaimType.inference:
        raise ExtractionValidationError(
            "CLAIM_SOURCE_GROUNDING_REQUIRED",
            "Non-inference claim extraction must be source-grounded.",
            {"claimText": claim.text},
        )


def validate_claim_result(raw_item: RawItem, value) -> ClaimExtractionResult:
    result = validate_model(ClaimExtractionResult, value)
    for claim in result.claims:
        validate_claim_candidate(raw_item, claim)
    return result


def validate_evidence_span_result(raw_item: RawItem, value) -> EvidenceSpanExtractionResult:
    result = validate_model(EvidenceSpanExtractionResult, value)
    for span in result.spans:
        validate_evidence_span(raw_item, span.evidenceSpan)
    return result


def validate_evidence_classification(raw_item: RawItem, value) -> EvidenceClassificationResult:
    result = validate_model(EvidenceClassificationResult, value)
    if not result.items:
        raise ExtractionValidationError("EVIDENCE_CLASSIFICATION_REQUIRED", "Evidence classification must include at least one item.")
    for item in result.items:
        validate_evidence_span(raw_item, item.evidenceSpan)
        if raw_item.source_type in COMMUNITY_SOURCE_TYPES and item.supportType in {SupportType.supports, SupportType.primary_evidence}:
            raise ExtractionValidationError(
                "COMMUNITY_EVIDENCE_NOT_FACT_SUPPORT",
                "Community/forum/social evidence may support signal or discussion only, not verified fact support.",
                {"sourceType": raw_item.source_type.value, "supportType": item.supportType.value},
            )
        if item.supportType == SupportType.primary_evidence and raw_item.source_type in {
            SourceType.news,
            SourceType.forum,
            SourceType.social,
        }:
            raise ExtractionValidationError(
                "SECONDARY_SOURCE_NOT_PRIMARY_EVIDENCE",
                "Secondary or community sources cannot be labeled primary evidence.",
                {"sourceType": raw_item.source_type.value},
            )
    return result


def validate_contradiction_result(raw_item: RawItem, value) -> ContradictionDetectionResult:
    result = validate_model(ContradictionDetectionResult, value)
    for contradiction in result.contradictions:
        validate_evidence_span(raw_item, contradiction.evidenceA, field_name="evidenceA")
        validate_evidence_span(raw_item, contradiction.evidenceB, field_name="evidenceB")
    return result
